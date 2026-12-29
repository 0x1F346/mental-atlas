"""Run the extraction pipeline over the synthetic fixtures and score it.

Each fixture is processed in its own throwaway user, so fixtures do not see each
other's concepts. The users are deleted afterwards.
"""

import datetime
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, make_url, select, text
from sqlalchemy.orm import Session

from atlas.db.models import Evidence, Node, ProviderCall, Run, Source, Statement
from atlas.db.seed import create_user
from atlas.db.session import get_engine, user_session
from atlas.domain import costs
from atlas.domain.generated.vocabulary import (
    VOCABULARY_VERSION,
    NodeType,
    RecordState,
    SourceKind,
)
from atlas.evaluation.fixtures import Fixture, ingest, load_fixture
from atlas.evaluation.oracle import oracle_handlers
from atlas.evaluation.scorecard import Tally, render, score_fixture, stored_names
from atlas.pipeline import models as model_choice
from atlas.pipeline.handlers import HANDLERS
from atlas.pipeline.runner import drain
from atlas.pipeline.stages import PIPELINE_VERSION
from atlas.providers import metering
from atlas.providers.base import Providers, TextBlock, ToolCall
from atlas.providers.fakes import FakeBlobStore, FakeEmbedder, FakeExtractionModel, FakeTranscriber
from atlas.providers.registry import build_providers
from atlas.review.modes import ReviewMode, set_review_modes
from atlas.settings import REPO_ROOT, Settings

EVAL_EMAIL_SUFFIX = "@eval.invalid"
HISTORY = REPO_ROOT / "evals" / "history.jsonl"
JUDGE_SAMPLE = 40

JUDGE_PROMPT = (
    "You are checking one entry in a personal atlas built from what a person and their "
    "therapist said. Decide whether the cited statements support the entry: a reader who "
    "saw only these statements would agree the entry is a fair reading of them. An entry "
    "marked as inferred needs real grounds in the statements, not certainty. An entry with "
    "status `observed` is something the therapist said about the person: it is supported "
    "when the therapist's statement says it, also when the person answers that they do "
    "not agree. That answer is kept on the entry with stance `contradicts`, so that both "
    "sides are seen, and is no reason to call the entry unsupported. Answer that it "
    "is not supported if it adds something the statements do not say or imply. The date "
    "of the source is given: a date in the entry that follows from it and from the "
    'statements ("on Saturday", "next month") is not an addition.'
)
JUDGE_TOOL: dict[str, Any] = {
    "name": "judge_support",
    "description": "Say whether the statements support the atlas entry.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["supported", "reason"],
        "properties": {"supported": {"type": "boolean"}, "reason": {"type": "string"}},
    },
}


@dataclass
class EvalResult:
    results: dict[str, float | None]
    per_fixture: dict[str, dict[str, float | None]]
    usage: dict[str, int]
    failed: list[str]
    scorecard: str
    all_met: bool
    # The model and effort per use, and the estimated cost of the extraction calls
    # (the judge's own calls are not counted).
    model_set: dict[str, str] = field(default_factory=dict)
    cost_usd: float = 0.0
    unpriced_calls: int = 0
    # The judge's calls, priced separately so a night's spending can be added up.
    judge_cost_usd: float = 0.0
    notes: list[str] = field(default_factory=list)
    # What each invented source left, by name. Only filled when asked for (D-193).
    stored: list[str] = field(default_factory=list)


def oracle_providers(fixtures: list[Fixture]) -> Providers:
    return Providers(
        blobs=FakeBlobStore(),
        transcriber=FakeTranscriber(),
        extraction=FakeExtractionModel(oracle_handlers(fixtures)),
        embedder=FakeEmbedder(),
    )


def judge(
    session: Session,
    source_id: uuid.UUID,
    providers: Providers,
    model: str,
    effort: str | None = None,
) -> dict[uuid.UUID, bool]:
    """Ask the model whether each stored concept is supported by the statements it cites."""
    statement_ids = select(Statement.id).where(Statement.source_id == source_id)
    nodes = session.scalars(
        select(Node)
        .where(
            Node.id.in_(
                select(Evidence.target_id).where(
                    Evidence.target_kind == "node", Evidence.statement_id.in_(statement_ids)
                )
            ),
            Node.state == RecordState.ACTIVE.value,
            Node.type != NodeType.UNSORTED.value,
            Node.is_system.is_(False),
        )
        .order_by(Node.id)
        .limit(JUDGE_SAMPLE)
    ).all()
    verdicts: dict[uuid.UUID, bool] = {}
    source = session.get(Source, source_id)
    source_date = source.occurred_at.date().isoformat() if source is not None else None
    for node in nodes:
        cited = session.execute(
            select(Statement.speaker_role, Statement.text, Evidence.basis, Evidence.stance)
            .join(Evidence, Evidence.statement_id == Statement.id)
            .where(Evidence.target_kind == "node", Evidence.target_id == node.id)
        ).all()
        entry = {
            "source_date": source_date,
            "entry": {
                "type": node.type,
                "kind": node.kind,
                "name": node.name,
                "status": node.status,
            },
            "statements": [
                {"speaker": role, "statement": said, "marked": basis, "stance": stance}
                for role, said, basis, stance in cited
            ],
        }
        answer = providers.extraction.call(
            ToolCall(
                model, [TextBlock(JUDGE_PROMPT)], [TextBlock(json.dumps(entry, indent=1))],
                JUDGE_TOOL, max_tokens=400, purpose="judge_support", effort=effort,
            )
        )  # fmt: skip
        verdicts[node.id] = bool(answer.data.get("supported"))
    return verdicts


# The databases a scorecard may run in. It makes users, works off every queued job of
# every user and deletes every eval user, so it never runs where the owner's data is.
SCRATCH_DATABASES = frozenset({"atlas_scratch", "atlas_test"})


class EvalRefused(Exception):
    """A scorecard was started where it must not run. The message is safe to show."""


def require_scratch(settings: Settings) -> None:
    """Refuse to go on unless both database addresses name a scratch database."""
    for address in (settings.database_url, settings.database_owner_url):
        if make_url(address.get_secret_value()).database not in SCRATCH_DATABASES:
            raise EvalRefused(
                "A scorecard runs only in a scratch database. Use the make target "
                "(make eval, make eval-fake, make eval-companion), which names one."
            )


def delete_eval_users(settings: Settings) -> int:
    engine = create_engine(settings.database_owner_url.get_secret_value())
    with engine.begin() as connection:
        deleted = connection.execute(
            text("DELETE FROM users WHERE email LIKE :pattern"),
            {"pattern": f"%{EVAL_EMAIL_SUFFIX}"},
        ).rowcount
    engine.dispose()
    return int(deleted)


def run_eval(
    settings: Settings,
    fixture_names: list[str],
    *,
    live: bool,
    history: Path | None = HISTORY,
    names: bool = False,
) -> EvalResult:
    """Run the fixtures and score them. `names` also lists what was stored, by name: the
    fixtures are the invented ones of this repository and the database is a scratch one,
    and nothing else is ever read here (D-193)."""
    require_scratch(settings)
    stored: list[str] = []
    # This scorecard measures extraction; the analysis jobs have their own (M17).
    settings = settings.model_copy(update={"analysis_jobs": False, "insight_jobs": False})
    fixtures = [load_fixture(name) for name in fixture_names]
    providers = build_providers(settings) if live else oracle_providers(fixtures)
    total = Tally()
    per_fixture: dict[str, dict[str, float | None]] = {}
    usage: dict[str, int] = {}
    failed: list[str] = []
    models: set[str] = set()
    prompts: set[str] = set()
    calls: list[ProviderCall] = []
    model_set = model_choice.defaults(settings).as_choice()
    judge_uses: list[metering.ProviderUse] = []
    try:
        for fixture in fixtures:
            with Session(get_engine()) as session, session.begin():
                user_id = create_user(
                    session, f"{fixture.name}-{uuid.uuid4().hex[:8]}{EVAL_EMAIL_SUFFIX}"
                )
                # The scorecard measures extraction, so its throwaway users commit unreviewed.
                set_review_modes(session, user_id, dict.fromkeys(SourceKind, ReviewMode.OFF))
            with user_session(user_id) as session:
                source_id = ingest(session, user_id, fixture)
            drain(HANDLERS, providers, settings)
            with user_session(user_id) as session:
                source = session.get(Source, source_id)
                # A fixture that did not finish still cost what its calls cost.
                calls += list(
                    session.scalars(select(ProviderCall).where(ProviderCall.source_id == source_id))
                )
                if source is None or source.status != "ready":
                    # Why, by the stage's own code. It carries no content.
                    last = session.scalars(
                        select(Run)
                        .where(Run.source_id == source_id, Run.error.is_not(None))
                        .order_by(Run.started_at.desc())
                    ).first()
                    why = f" ({last.kind}: {last.error})" if last else ""
                    session.expunge_all()
                    failed.append(f"{fixture.name}{why}")
                    continue
                # The judge stays on the default extraction model whatever is being
                # scored, so two model sets are judged by the same reader.
                verdicts = None
                if live:
                    with metering.collecting() as uses:
                        verdicts = judge(
                            session,
                            source_id,
                            providers,
                            settings.extraction_model,
                            settings.extraction_effort,
                        )
                    judge_uses += uses
                tally = score_fixture(session, source_id, fixture, verdicts)
                if names:
                    stored += stored_names(session, source_id, fixture)
                for run in session.scalars(select(Run).where(Run.source_id == source_id)):
                    for key, value in (run.usage or {}).items():
                        if key.endswith("_tokens"):
                            usage[key] = usage.get(key, 0) + int(value)
                    if run.model:
                        models.add(run.model)
                    if run.prompt_version:
                        prompts.add(run.prompt_version)
            per_fixture[fixture.name] = tally.results()
            total.merge(tally)
    finally:
        delete_eval_users(settings)

    spend = costs.total(calls, settings.prices)
    judge_spend = costs.total(judge_uses, settings.prices)
    results = total.results()
    scorecard, all_met = render(results)
    all_met = all_met and not failed
    if history is not None:
        history.parent.mkdir(parents=True, exist_ok=True)
        line = {
            "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
            "providers": "live" if live else "oracle",
            "models": sorted(models),
            "prompt_versions": sorted(prompts),
            "schema_version": VOCABULARY_VERSION,
            "pipeline_version": PIPELINE_VERSION,
            "thresholds": {
                "accept": settings.match_accept_threshold,
                "review": settings.match_review_threshold,
                "review_inner": settings.match_review_threshold_inner,
            },
            "fixtures": fixture_names,
            "failed": failed,
            "results": results,
            "usage": usage,
            "model_set": model_set,
            "cost_usd": round(spend.cost_usd, 4),
            "judge_cost_usd": round(judge_spend.cost_usd, 4),
            "all_met": all_met,
        }
        with history.open("a") as handle:
            handle.write(json.dumps(line, sort_keys=True) + "\n")
    return EvalResult(
        results,
        per_fixture,
        usage,
        failed,
        scorecard,
        all_met,
        model_set,
        spend.cost_usd,
        spend.unpriced_calls,
        judge_spend.cost_usd,
        total.notes,
        stored,
    )
