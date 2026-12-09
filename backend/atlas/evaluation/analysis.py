"""The analysis scorecard (M17-T6, plan v2 section 12).

Each fixture under `evals/analysis/` is an invented graph, given as test-data
sources, with the themes, patterns, tensions and blind spots a reader would expect in
it, worked out by hand. The sources go through the real pipeline, the analysis jobs
run as the worker runs them, and what they stored is compared with what was expected.
Then one more source is added, to see which themes keep their id, and every job is
run once more, to see that a re-run changes no row count.

The jobs are code. The one model call is the naming of a theme, which this scorecard
does not judge: a live run shows only that naming works and what it costs.

Prints names of fixtures, counts and codes only.
"""

import datetime
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.analysis import derived, runner
from atlas.analysis.kinds import KINDS
from atlas.db.models import ProviderCall, Source, Theme, ThemeMember
from atlas.db.seed import create_user
from atlas.db.session import get_engine, user_session
from atlas.domain import costs
from atlas.domain.generated.vocabulary import SourceKind, SourceStatus
from atlas.evaluation.runner import EVAL_EMAIL_SUFFIX, delete_eval_users, require_scratch
from atlas.graph.store import GraphStore, load_graph
from atlas.pipeline import sources
from atlas.pipeline.fake_extraction import default_handlers
from atlas.pipeline.handlers import HANDLERS
from atlas.pipeline.runner import drain
from atlas.pipeline.test_data import parse_test_data
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeBlobStore, FakeEmbedder, FakeExtractionModel, FakeTranscriber
from atlas.review.modes import ReviewMode, set_review_modes
from atlas.settings import REPO_ROOT, Settings

FIXTURES = REPO_ROOT / "evals" / "analysis"
HISTORY = FIXTURES / "history.jsonl"
THEMES, PATTERNS, TENSIONS, BLIND_SPOTS = "themes", "patterns", "tensions", "blind_spots"
KINDS_SCORED = (PATTERNS, THEMES, TENSIONS, BLIND_SPOTS)
# The plan names the measures and no figures; these are Claude Code's (D-103).
TARGETS = {PATTERNS: 0.9, THEMES: 0.8, TENSIONS: 0.9, BLIND_SPOTS: 0.9}
STABILITY_TARGET = 0.9


@dataclass(frozen=True)
class AnalysisSource:
    title: str
    occurred_at: datetime.datetime
    data: dict[str, Any]


@dataclass(frozen=True)
class AnalysisFixture:
    name: str
    sources: list[AnalysisSource]
    added: AnalysisSource
    expected: dict[str, set[Any]]


def _source(raw: dict[str, Any]) -> AnalysisSource:
    parse_test_data(raw["data"])  # A fixture the importer would refuse is refused here.
    return AnalysisSource(
        str(raw["title"]), datetime.datetime.fromisoformat(raw["occurred_at"]), raw["data"]
    )


def _expected(raw: dict[str, Any]) -> dict[str, set[Any]]:
    return {
        THEMES: {frozenset(members) for members in raw[THEMES]},
        PATTERNS: {(tuple(p["steps"]), frozenset(p["events"])) for p in raw[PATTERNS]},
        TENSIONS: {frozenset(sides) for sides in raw[TENSIONS]},
        BLIND_SPOTS: set(raw[BLIND_SPOTS]),
    }


def load_fixtures(directory: Path = FIXTURES) -> list[AnalysisFixture]:
    fixtures = []
    for path in sorted(directory.glob("*.json")):
        raw = json.loads(path.read_text())
        fixtures.append(
            AnalysisFixture(
                name=str(raw["name"]),
                sources=[_source(source) for source in raw["sources"]],
                added=_source(raw["added"]),
                expected=_expected(raw["expected"]),
            )
        )
    return fixtures


def fake_providers() -> Providers:
    return Providers(
        blobs=FakeBlobStore(),
        transcriber=FakeTranscriber(),
        extraction=FakeExtractionModel(default_handlers()),
        embedder=FakeEmbedder(),
    )


def live_providers(settings: Settings) -> Providers:
    """The live model for the one call there is, the naming of a theme. Test data needs
    no extraction, and nothing here reads an embedding, so the embedder stays a fake."""
    from atlas.providers.anthropic_model import AnthropicExtractionModel

    key = settings.anthropic_api_key
    return Providers(
        blobs=FakeBlobStore(),
        transcriber=FakeTranscriber(),
        extraction=AnthropicExtractionModel(
            key.get_secret_value() if key else None,
            fallback_models=tuple(settings.fallback_models),
            fallbacks=settings.extraction_fallbacks,
        ),
        embedder=FakeEmbedder(),
    )


@dataclass
class Count:
    expected: int = 0
    found: int = 0
    right: int = 0

    def add(self, expected: set[Any], found: set[Any]) -> None:
        self.expected += len(expected)
        self.found += len(found)
        self.right += len(expected & found)

    @property
    def recall(self) -> float | None:
        return self.right / self.expected if self.expected else None

    @property
    def precision(self) -> float | None:
        return self.right / self.found if self.found else None


@dataclass
class AnalysisOutcome:
    counts: dict[str, Count] = field(default_factory=lambda: {k: Count() for k in KINDS_SCORED})
    themes_before: int = 0
    themes_kept: int = 0
    unevidenced: int = 0
    rows_changed: int = 0
    failed: list[str] = field(default_factory=list)
    # What was missed or was extra, as "fixture: kind missed 1, extra 0".
    notes: list[str] = field(default_factory=list)
    named_by_model: int = 0
    named_by_code: int = 0
    model: str | None = None
    cost_usd: float = 0.0
    unpriced_calls: int = 0

    @property
    def stability(self) -> float | None:
        return self.themes_kept / self.themes_before if self.themes_before else None

    def rows(self) -> list[tuple[str, str, str, bool | None]]:
        def share(value: float | None) -> str:
            return "n/a" if value is None else f"{value:.1%}"

        def met(value: float | None, target: float) -> bool | None:
            return None if value is None else value >= target

        rows: list[tuple[str, str, str, bool | None]] = []
        for kind in KINDS_SCORED:
            count, target = self.counts[kind], TARGETS[kind]
            label = kind.replace("_", " ").rstrip("s").capitalize()
            rows.append((f"{label} recall", share(count.recall), f">= {target:.0%}",
                         met(count.recall, target)))  # fmt: skip
            rows.append((f"{label} precision", share(count.precision), f">= {target:.0%}",
                         met(count.precision, target)))  # fmt: skip
        stable = met(self.stability, STABILITY_TARGET)
        rows.append(("Theme stability, one source added", share(self.stability),
                     f">= {STABILITY_TARGET:.0%}", stable))  # fmt: skip
        rows.append(("Derived items with no evidence", str(self.unevidenced), "0",
                     self.unevidenced == 0))  # fmt: skip
        rows.append(("Rows changed by a re-run", str(self.rows_changed), "0",
                     self.rows_changed == 0))  # fmt: skip
        return rows

    @property
    def all_met(self) -> bool:
        return not self.failed and all(met is not False for *_, met in self.rows())

    def scorecard(self) -> str:
        lines = [f"{'Measure':<40}{'Result':>8}{'Target':>10}  Met"]
        for name, result, target, met in self.rows():
            mark = "" if met is None else ("yes" if met else "NO")
            lines.append(f"{name:<40}{result:>8}{target:>10}  {mark}")
        return "\n".join(lines)


def found_in(session: Session, graph: GraphStore) -> dict[str, set[Any]]:
    """What the jobs stored, in the shape the fixtures expect it: by name."""

    def name(node_id: uuid.UUID) -> str:
        node = graph.node(node_id)
        return node.name if node is not None else f"gone:{node_id}"

    members: dict[uuid.UUID, set[str]] = {}
    for theme_id, node_id in session.execute(select(ThemeMember.theme_id, ThemeMember.node_id)):
        members.setdefault(theme_id, set()).add(name(node_id))
    found: dict[str, set[Any]] = {
        THEMES: {frozenset(names) for names in members.values()},
        PATTERNS: set(),
        TENSIONS: set(),
        BLIND_SPOTS: set(),
    }
    for item in derived.stored(session):
        if item.type == "pattern":
            steps = tuple(name(i) for i in item.cited("HAS_STEP"))
            found[PATTERNS].add((steps, frozenset(name(i) for i in item.cited("SEEN_IN"))))
        elif item.type == "tension":
            found[TENSIONS].add(frozenset(name(i) for i in item.cited("BETWEEN")))
        else:
            found[BLIND_SPOTS] |= {name(i) for i in item.cited("CONCERNS")}
    return found


def unevidenced(session: Session, graph: GraphStore) -> int:
    """Derived items that rest on nothing: one that cites no concept, or cites one that
    is not in the live graph or has no live quote behind it."""

    def backed(node_id: uuid.UUID) -> bool:
        return graph.node(node_id) is not None and bool(graph.evidence(node_id))

    bare = sum(
        not item.links or not all(backed(link.to_id) for link in item.links)
        for item in derived.stored(session)
    )
    members: dict[uuid.UUID, list[uuid.UUID]] = {
        theme_id: [] for theme_id in session.scalars(select(Theme.id))
    }
    for theme_id, node_id in session.execute(select(ThemeMember.theme_id, ThemeMember.node_id)):
        members[theme_id].append(node_id)
    return bare + sum(not ids or not all(backed(i) for i in ids) for ids in members.values())


def row_counts(session: Session) -> dict[str, int]:
    items = derived.stored(session)
    return {
        "themes": session.scalar(select(func.count()).select_from(Theme)) or 0,
        "theme_members": session.scalar(select(func.count()).select_from(ThemeMember)) or 0,
        "derived_items": len(items),
        "derived_links": sum(len(item.links) for item in items),
    }


def _add(
    user_id: uuid.UUID, source: AnalysisSource, providers: Providers, settings: Settings
) -> bool:
    """Send one test-data source through the pipeline and the jobs it queues."""
    with user_session(user_id) as session:
        source_id = sources.create_test_data_source(
            session,
            user_id,
            providers.blobs,
            title=source.title,
            occurred_at=source.occurred_at,
            payload=json.dumps(source.data, sort_keys=True).encode(),
        ).id
    drain(HANDLERS, providers, settings, limit=200)
    with user_session(user_id) as session:
        stored = session.get(Source, source_id)
        return stored is not None and stored.status == SourceStatus.READY.value


def run_analysis_eval(
    settings: Settings,
    providers: Providers,
    fixtures: list[AnalysisFixture],
    *,
    live: bool,
    history: Path | None = None,
) -> AnalysisOutcome:
    require_scratch(settings)
    settings = settings.model_copy(update={"analysis_jobs": True, "insight_jobs": False})
    outcome = AnalysisOutcome(model=settings.analysis_model or settings.small_model)
    calls: list[ProviderCall] = []
    try:
        for fixture in fixtures:
            with Session(get_engine()) as session, session.begin():
                user_id = create_user(
                    session, f"analysis-{fixture.name}-{uuid.uuid4().hex[:8]}{EVAL_EMAIL_SUFFIX}"
                )
                set_review_modes(session, user_id, dict.fromkeys(SourceKind, ReviewMode.OFF))
            if not all([_add(user_id, source, providers, settings) for source in fixture.sources]):
                outcome.failed.append(fixture.name)
                continue
            with user_session(user_id) as session:
                graph = load_graph(session, with_evidence=True)
                found = found_in(session, graph)
                for kind in KINDS_SCORED:
                    expected = fixture.expected[kind]
                    outcome.counts[kind].add(expected, found[kind])
                    missed, extra = len(expected - found[kind]), len(found[kind] - expected)
                    if missed or extra:
                        outcome.notes.append(
                            f"{fixture.name}: {kind} missed {missed}, extra {extra}"
                        )
                outcome.unevidenced += unevidenced(session, graph)
                before = {t.id: (t.name, t.colour) for t in session.scalars(select(Theme))}

            # One source more: a theme that is still there keeps its id, name and colour.
            if not _add(user_id, fixture.added, providers, settings):
                outcome.failed.append(fixture.name)
                continue
            with user_session(user_id) as session:
                after = {t.id: (t.name, t.colour) for t in session.scalars(select(Theme))}
                outcome.themes_before += len(before)
                outcome.themes_kept += sum(after.get(key) == value for key, value in before.items())
                outcome.unevidenced += unevidenced(session, load_graph(session, with_evidence=True))
                sources_named = {
                    source: session.scalar(
                        select(func.count()).select_from(Theme).where(Theme.name_source == source)
                    )
                    or 0
                    for source in ("model", "code")
                }
                outcome.named_by_model += sources_named["model"]
                outcome.named_by_code += sources_named["code"]
                # Every job once more: nothing new to find, so no row count may move.
                rows = row_counts(session)
                for kind in KINDS:
                    runner.run(session, user_id, kind, providers, settings)
                again = row_counts(session)
                outcome.rows_changed += sum(abs(again[key] - rows[key]) for key in rows)
                calls += list(session.scalars(select(ProviderCall)))
    finally:
        delete_eval_users(settings)
    spend = costs.total(calls, settings.prices)
    outcome.cost_usd, outcome.unpriced_calls = spend.cost_usd, spend.unpriced_calls
    if live and history is not None:
        history.parent.mkdir(parents=True, exist_ok=True)
        line = {
            "at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
            "fixtures": [fixture.name for fixture in fixtures],
            "model": outcome.model,
            "results": {name: result for name, result, _, _ in outcome.rows()},
            "named_by_model": outcome.named_by_model,
            "named_by_code": outcome.named_by_code,
            "cost_usd": round(outcome.cost_usd, 4),
            "all_met": outcome.all_met,
        }
        with history.open("a") as handle:
            handle.write(json.dumps(line) + "\n")
    return outcome
