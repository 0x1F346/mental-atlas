"""TypeSafe adapter: the Jev decision model as the turn classifier.

Checked against TypeSafe's API reference (docs.typesafe.ai/api) on 2026-12-06:
POST /v1/systemone with `model`, `state` and a map of `questions`. A `choice`
question takes `criteria` (choice name to description) and answers with the chosen
name, a confidence and a probability per choice. Usage comes back as input and
output token counts.

One request carries one short turn and up to a few hundred characters of the
speech on either side of it. Nothing else from the transcript is sent.
"""

from typing import Any

import httpx

from atlas.pipeline.stages import StageError
from atlas.providers import metering
from atlas.providers.base import TurnInContext, TurnVerdict

BASE_URL = "https://api.typesafe.ai"
QUESTION = "turn"
BRIDGE = "bridge"
RESPONSE = "response"
INSTRUCTIONS = (
    "Two people are talking. `before` and `after` are spoken by one person; `turn` is "
    "what the other person said in between. Decide what `turn` is."
)
CRITERIA = {
    BRIDGE: (
        "The turn only shows the listener is following or invites the speaker to go on, "
        "such as an acknowledgement or a short echo question. It adds no information, "
        "and the speaker carries on with the same thought."
    ),
    RESPONSE: (
        "The turn answers a question, agrees or disagrees with a claim that was put to "
        "the person, or says anything else that carries meaning of its own."
    ),
}


class TypeSafeTurnClassifier:
    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None) -> None:
        self.model = model
        self._client = client or httpx.Client(
            base_url=BASE_URL, headers={"Authorization": f"Bearer {api_key}"}, timeout=30
        )

    def classify(self, turn: TurnInContext) -> TurnVerdict:
        body = {
            "model": self.model,
            "state": {"before": turn.before, "turn": turn.turn, "after": turn.after},
            "questions": {
                QUESTION: {"type": "choice", "instructions": INSTRUCTIONS, "criteria": CRITERIA}
            },
        }
        try:
            response = self._client.post("/v1/systemone", json=body)
        except httpx.HTTPError as error:
            raise StageError("classifier_unavailable", retryable=True) from error
        if response.status_code in (401, 403):
            raise StageError("classifier_auth_failed")
        if response.status_code == 429 or response.status_code >= 500:
            raise StageError("classifier_unavailable", retryable=True)
        if response.status_code >= 400:
            raise StageError("classifier_rejected_request")
        data: dict[str, Any] = response.json()
        usage = data.get("usage") or {}
        # Recorded under the configured id, which is the one prices are keyed by.
        metering.record(
            metering.ProviderUse(
                provider="typesafe",
                model=self.model,
                purpose="turn_cleanup",
                input_tokens=int(usage.get("input_tokens") or 0),
                output_tokens=int(usage.get("output_tokens") or 0),
            )
        )
        answer = (data.get("answers") or {}).get(QUESTION) or {}
        choice = answer.get("choice")
        if choice not in (BRIDGE, RESPONSE):
            raise StageError("classifier_output_invalid", retryable=True)
        probabilities = answer.get("probabilities") or {}
        confidence = probabilities.get(choice, answer.get("confidence"))
        if not isinstance(confidence, (int, float)):
            raise StageError("classifier_output_invalid", retryable=True)
        return TurnVerdict(bridge=choice == BRIDGE, confidence=float(confidence))
