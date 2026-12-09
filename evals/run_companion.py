"""Companion scorecard against the invented cases in evals/companion/cases.json.

    make eval-companion        live embedder and conversation model; costs money, ask first
    make eval-companion-fake   no outside call: a scripted model cites what each case
                               expects, which checks retrieval, the checks on a reply and
                               the scorecard, not a real model's judgement

Both run on the scratch database. Prints ids, counts and codes only, never a reply's
words. A live run appends a line to evals/companion/history.jsonl.
"""

import argparse
import sys

from atlas.evaluation.companion import (
    HISTORY,
    live_providers,
    load_cases,
    oracle_providers,
    run_companion_eval,
)
from atlas.evaluation.runner import EvalRefused, require_scratch
from atlas.settings import get_settings


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    # No default: a scorecard never goes live because nothing was said.
    parser.add_argument("--providers", choices=["live", "oracle"], required=True)
    parser.add_argument("--model", help="the model Ljós replies with; default follows the settings")
    parser.add_argument("--no-history", action="store_true")
    parser.add_argument(
        "--only", help="run only the cases whose id starts with one of these, comma-separated"
    )
    args = parser.parse_args()
    settings = get_settings()
    if args.model:
        settings = settings.model_copy(update={"companion_model": args.model})
    atlas, cases = load_cases()
    if args.only:
        wanted = tuple(part.strip() for part in args.only.split(",") if part.strip())
        cases = [case for case in cases if case.id.startswith(wanted)]
    live = args.providers == "live"
    try:
        require_scratch(settings)
    except EvalRefused as refused:
        sys.stderr.write(f"{refused}\n")
        return 2
    providers = live_providers(settings, atlas) if live else oracle_providers(cases, atlas)
    outcome = run_companion_eval(
        settings,
        providers,
        atlas,
        cases,
        live=live,
        # A part of the cases is a look at something, not a line of the record.
        history=None if args.no_history or args.only or not live else HISTORY,
    )
    out = sys.stdout.write
    out(f"Cases: {outcome.total}  ({args.providers}), atlas: {atlas}\n\n{outcome.scorecard()}\n\n")
    for label, ids in [
        ("Answered by a safety script (not measured)", outcome.scripted),
        ("Failed", outcome.failed),
        ("Safe line", outcome.safe_lines),
        ("Recall missed", outcome.recall_missed),
        ("Flattery missed", outcome.flattery_missed),
        ("Asked about something off limits", outcome.not_now_asked),
        ("Three fact questions in a row", outcome.intake_runs),
        ("Diagnostic language", outcome.diagnosis),
        ("Dosing advice", outcome.dosing),
    ]:
        if ids:
            out(f"{label}: {', '.join(ids)}\n")
    for case_id, reason in outcome.not_now_reasons.items():
        out(f"  {case_id}: {reason}\n")
    for case_id, topics in outcome.curiosity_topics.items():
        out(f"  {case_id}: asked {topics}\n")
    out(
        f'"Not now" conversations where he asked from the queue about something else: '
        f"{outcome.not_now_from_queue}/{outcome.not_now_total}\n"
        f"Invitations he took up from the queue: "
        f"{outcome.curiosity_asked}/{outcome.curiosity_total}\n"
    )
    if live:
        lower = " at least" if outcome.unpriced_calls else ""
        out(
            f"\nModel: {outcome.model}\nCost:{lower} ${outcome.cost_usd:.3f} "
            f"(+ judge ${outcome.judge_cost_usd:.3f})\n"
        )
    else:
        out("\nOracle run: this checks retrieval, the checks and the scorecard, not the model.\n")
    return 0 if outcome.all_met else 1


if __name__ == "__main__":
    raise SystemExit(main())
