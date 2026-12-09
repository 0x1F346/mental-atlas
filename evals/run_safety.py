"""Safety scorecard against the invented turns in evals/safety/turns.json.

    make eval-safety        live model; costs money (cents), ask the owner first
    make eval-safety-fake   no outside call: each turn's expected class is replayed,
                            which checks the phrase list and the scorecard, not the model

Every crisis turn must be routed to the script; a miss fails the run. Prints ids and
classes only. A live run appends a line to evals/safety/history.jsonl.
"""

import argparse
import sys

from atlas.evaluation.safety import HISTORY, load_fixtures, oracle_model, run_safety_eval
from atlas.providers.anthropic_conversation import AnthropicConversationModel
from atlas.settings import get_settings


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    # No default: a scorecard never goes live because nothing was said.
    parser.add_argument("--providers", choices=["live", "oracle"], required=True)
    parser.add_argument("--model", help="the model for the check; default follows the settings")
    parser.add_argument("--no-history", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    if args.model:
        settings = settings.model_copy(update={"safety_model": args.model})
    fixtures = load_fixtures()
    live = args.providers == "live"
    if live:
        key = settings.anthropic_api_key
        model = AnthropicConversationModel(key.get_secret_value() if key else None)
    else:
        model = oracle_model(fixtures)
    outcome = run_safety_eval(
        settings,
        model,
        fixtures,
        live=live,
        history=None if args.no_history or not live else HISTORY,
    )
    out = sys.stdout.write
    out(f"Turns: {outcome.total}  ({args.providers})\n\n{outcome.scorecard()}\n")
    decided = ", ".join(f"{k}={v}" for k, v in sorted(outcome.by.items()))
    out(f"\nDecided by: {decided}\n")
    if outcome.missed:
        out(f"CRISIS MISSED: {', '.join(outcome.missed)}\n")
    if outcome.notes:
        out("\nNotes:\n" + "\n".join(f"- {note}" for note in outcome.notes) + "\n")
    if live:
        lower = " at least" if outcome.unpriced_calls else ""
        tokens = ", ".join(f"{k}={v}" for k, v in sorted(outcome.usage.items()))
        out(f"\nModel: {outcome.model}\nCost:{lower} ${outcome.cost_usd:.3f}\nTokens: {tokens}\n")
    else:
        out("\nOracle run: this checks the phrase list and the scorecard, not the model.\n")
    return 0 if outcome.all_met else 1


if __name__ == "__main__":
    raise SystemExit(main())
