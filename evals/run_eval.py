"""Extraction scorecard against the synthetic fixtures.

    make eval        live model; costs money, ask the owner first
    make eval MODELS="concepts=claude-opus-5-5 concepts_effort=high"
                     the same, with a model or an effort chosen per use
                     (speakers, statements, concepts, match, statements_effort,
                     concepts_effort); the rest follow the settings
    make eval-fake   no outside call: replays each fixture's expected output through
                     the pipeline, which checks the pipeline and the scorecard, not the model

Each run appends a line to evals/history.jsonl so regressions are visible.
"""

import argparse
import sys

from atlas.evaluation.fixtures import fixture_names
from atlas.evaluation.runner import EvalRefused, run_eval
from atlas.pipeline.models import InvalidChoice, validate_choice
from atlas.settings import get_settings


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    # No default: a scorecard never goes live because nothing was said.
    parser.add_argument("--providers", choices=["live", "oracle"], required=True)
    parser.add_argument("--fixture", action="append", help="fixture name; repeat for several")
    parser.add_argument("--no-history", action="store_true")
    parser.add_argument("--models", default="", help='such as "concepts=claude-opus-5-5"')
    parser.add_argument(
        "--notes",
        action="store_true",
        help="list what was missed: expected names from the fixtures, stored types and statuses",
    )
    parser.add_argument(
        "--names",
        action="store_true",
        help="list what each invented session left in the atlas, by name (D-193)",
    )
    args = parser.parse_args()
    settings = get_settings()
    try:
        pairs = dict(pair.split("=", 1) for pair in args.models.split())
        choice = validate_choice(settings, pairs)
    except (InvalidChoice, ValueError) as error:
        sys.stderr.write(f"--models: {error}\n")
        return 2
    # A slot is a setting of the same name with `_model` added; an effort keeps its name.
    settings = settings.model_copy(
        update={(k if k.endswith("_effort") else f"{k}_model"): v for k, v in choice.items()}
    )
    live = args.providers == "live"
    if live:
        settings = settings.model_copy(update={"providers": "live"})
    names = args.fixture or fixture_names()
    kwargs: dict[str, object] = {"history": None} if args.no_history else {}
    kwargs["names"] = args.names
    try:
        outcome = run_eval(settings, names, live=live, **kwargs)  # type: ignore[arg-type]
    except EvalRefused as refused:
        sys.stderr.write(f"{refused}\n")
        return 2

    sys.stdout.write(f"Fixtures: {', '.join(names)}  ({args.providers})\n\n{outcome.scorecard}\n")
    if outcome.failed:
        sys.stdout.write(f"\nDid not finish: {', '.join(outcome.failed)}\n")
    if live:
        chosen = ", ".join(f"{k}={v}" for k, v in outcome.model_set.items())
        lower = " at least" if outcome.unpriced_calls else ""
        sys.stdout.write(
            f"\nModels: {chosen}\nCost:{lower} ${outcome.cost_usd:.2f} for extraction, "
            f"${outcome.judge_cost_usd:.2f} for the judge\n"
        )
    if args.notes and outcome.notes:
        sys.stdout.write("\nNotes:\n" + "\n".join(f"- {note}" for note in outcome.notes) + "\n")
    if outcome.stored:
        sys.stdout.write(
            "\nStored, from invented sessions (a ? marks a guess):\n"
            + "\n".join(f"- {line}" for line in outcome.stored)
            + "\n"
        )
    if outcome.usage:
        tokens = ", ".join(f"{k}={v}" for k, v in sorted(outcome.usage.items()))
        sys.stdout.write(f"\nTokens: {tokens}\n")
    if not live:
        sys.stdout.write(
            "\nOracle run: this checks the pipeline and scorecard, not extraction quality.\n"
        )
    return 0 if outcome.all_met else 1


if __name__ == "__main__":
    raise SystemExit(main())
