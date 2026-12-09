"""Analysis scorecard against the invented graphs in evals/analysis/.

    make eval-analysis        live model for naming themes; costs money (cents), ask first
    make eval-analysis-fake   no outside call: themes are named by the fake

Themes, patterns, tensions and blind spots are found by code, so both runs measure
the same thing; a live run adds only the naming of themes, which is not judged. Both
run on the scratch database. Prints fixture names, counts and codes only. A live run
appends a line to evals/analysis/history.jsonl.
"""

import argparse
import sys

from atlas.evaluation.analysis import (
    HISTORY,
    fake_providers,
    live_providers,
    load_fixtures,
    run_analysis_eval,
)
from atlas.evaluation.runner import EvalRefused
from atlas.settings import get_settings


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    # No default: a scorecard never goes live because nothing was said.
    parser.add_argument("--providers", choices=["live", "fake"], required=True)
    parser.add_argument("--model", help="the model that names themes; default follows the settings")
    parser.add_argument("--no-history", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    if args.model:
        settings = settings.model_copy(update={"analysis_model": args.model})
    live = args.providers == "live"
    fixtures = load_fixtures()
    try:
        outcome = run_analysis_eval(
            settings,
            live_providers(settings) if live else fake_providers(),
            fixtures,
            live=live,
            history=None if args.no_history else HISTORY,
        )
    except EvalRefused as refused:
        sys.stderr.write(f"{refused}\n")
        return 2
    out = sys.stdout.write
    names = ", ".join(fixture.name for fixture in fixtures)
    out(f"Fixtures: {names}  ({args.providers})\n\n{outcome.scorecard()}\n")
    if outcome.failed:
        out(f"\nDid not finish: {', '.join(outcome.failed)}\n")
    if outcome.notes:
        out("\nNotes:\n" + "\n".join(f"- {note}" for note in outcome.notes) + "\n")
    out(
        f"\nThemes named by the model: {outcome.named_by_model}, by code: {outcome.named_by_code}\n"
    )
    if live:
        lower = " at least" if outcome.unpriced_calls else ""
        out(f"Model: {outcome.model}\nCost:{lower} ${outcome.cost_usd:.3f}\n")
    else:
        out("Fake run: the jobs are code and are measured in full; naming is not.\n")
    return 0 if outcome.all_met else 1


if __name__ == "__main__":
    raise SystemExit(main())
