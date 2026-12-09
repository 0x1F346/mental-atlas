"""Claude adapter for schema-constrained extraction calls.

Checked against the Anthropic API documentation on 2026-11-25. Current models
reject forced tool use, so the schema is enforced with structured outputs
(`output_config.format`) rather than a forced tool call. Requests are streamed so
long outputs do not hit HTTP timeouts. Code still validates everything returned.
"""

import json
from typing import Any

import anthropic
import httpx2

from atlas.pipeline.stages import StageError
from atlas.providers import metering
from atlas.providers.base import BatchAnswer, ToolCall, ToolResult

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MIN_MAX_TOKENS = 16000
# Constraints structured outputs does not accept; code enforces them after the call.
# Errors the SDK does not wrap: a connection that drops while a response is being read.
TRANSPORT_ERRORS = (anthropic.APIConnectionError, httpx2.TransportError)


def broke_midway(error: anthropic.APIStatusError) -> bool:
    """An error event inside a stream that had begun: the response's own status is 200,
    so the status says nothing, and the fault is the provider's, not the request's."""
    return error.status_code < 400


_UNSUPPORTED = frozenset({"minimum", "maximum", "minItems", "maxItems", "minLength", "maxLength"})


def supported_schema(schema: Any) -> Any:
    """A copy of a JSON schema without the constraints structured outputs rejects."""
    if isinstance(schema, dict):
        return {k: supported_schema(v) for k, v in schema.items() if k not in _UNSUPPORTED}
    if isinstance(schema, list):
        return [supported_schema(item) for item in schema]
    return schema


def message_params(request: ToolCall) -> dict[str, Any]:
    """The Messages request for one call. The same for a direct call and for a batch."""
    output_config: dict[str, Any] = {
        "format": {
            "type": "json_schema",
            "schema": supported_schema(request.tool["input_schema"]),
        }
    }
    if request.effort:
        output_config["effort"] = request.effort
    return {
        "model": request.model,
        "max_tokens": max(request.max_tokens, MIN_MAX_TOKENS),
        "system": [
            {"type": "text", "text": block.text}
            | ({"cache_control": {"type": "ephemeral"}} if block.cache else {})
            for block in request.system
        ],
        "messages": [
            {
                "role": "user",
                "content": [{"type": "text", "text": b.text} for b in request.user],
            }
        ],
        "output_config": output_config,
    }


def read_message(message: Any, purpose: str, *, batch: bool = False) -> ToolResult:
    """The checked answer in a response, with what it used reported for its cost."""
    usage = {
        name: int(getattr(message.usage, name, 0) or 0)
        for name in (
            "input_tokens",
            "output_tokens",
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        )
    }
    # Reported before the checks below: a refused or truncated call is still paid for.
    metering.record_model_call("anthropic", str(message.model), purpose, usage, batch=batch)
    if message.stop_reason == "refusal":
        raise StageError("model_refused")
    if message.stop_reason == "max_tokens":
        raise StageError("model_output_truncated")
    text = next((block.text for block in message.content if block.type == "text"), None)
    try:
        data = json.loads(text) if text else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise StageError("model_output_invalid", retryable=True)
    return ToolResult(data=data, model=str(message.model), usage=usage)


class AnthropicExtractionModel:
    def __init__(
        self,
        api_key: str | None,
        *,
        fallbacks: bool = True,
        fallback_models: tuple[str, ...] = (),
        client: Any | None = None,
    ) -> None:
        self._client = client or anthropic.Anthropic(api_key=api_key, max_retries=3)
        self._fallbacks = fallbacks
        self._fallback_models = fallback_models

    def call(self, request: ToolCall) -> ToolResult:
        params = message_params(request)
        # A declined request is retried server-side on the recommended fallback model,
        # for the models it is confirmed for and unless the call forbids it.
        use_fallback = (
            self._fallbacks and request.fallbacks and request.model in self._fallback_models
        )
        manager: Any
        try:
            if use_fallback:
                manager = self._client.beta.messages.stream(
                    betas=[FALLBACK_BETA], fallbacks="default", **params
                )
            else:
                manager = self._client.messages.stream(**params)
            with manager as stream:
                message: Any = stream.get_final_message()
        except anthropic.APIError as error:
            raise _stage_error(error) from error
        except httpx2.TransportError as error:
            raise StageError("model_unavailable", retryable=True) from error
        return read_message(message, request.purpose)


def _stage_error(error: anthropic.APIError) -> StageError:
    """The code for a failed request. It carries no content."""
    if isinstance(error, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return StageError("model_auth_failed")
    if isinstance(error, (anthropic.RateLimitError, anthropic.APIConnectionError)):
        return StageError("model_unavailable", retryable=True)
    if isinstance(error, anthropic.APIStatusError):
        if error.status_code >= 500 or broke_midway(error):
            return StageError("model_unavailable", retryable=True)
        return StageError("model_rejected_request")
    return StageError("model_unavailable", retryable=True)


class AnthropicExtractionBatches:
    """The Message Batches interface: the same requests, answered within a day at half
    the price. Checked against the Anthropic API documentation on 2026-12-09.

    A batch request cannot stream and cannot name a fallback model, so a declined
    request is `model_refused`. The purpose of each request is kept in its key, after
    the last hyphen, since a result carries nothing else of the request.
    """

    def __init__(self, api_key: str | None, *, client: Any | None = None) -> None:
        self._client: Any = client or anthropic.Anthropic(api_key=api_key, max_retries=3)

    def submit(self, requests: dict[str, ToolCall]) -> str:
        try:
            batch: Any = self._client.messages.batches.create(
                requests=[
                    {"custom_id": key, "params": message_params(request)}
                    for key, request in requests.items()
                ]
            )
        except anthropic.APIError as error:
            raise _stage_error(error) from error
        except httpx2.TransportError as error:
            raise StageError("model_unavailable", retryable=True) from error
        return str(batch.id)

    def fetch(self, batch_id: str) -> dict[str, BatchAnswer] | None:
        answers: dict[str, BatchAnswer] = {}
        try:
            batch: Any = self._client.messages.batches.retrieve(batch_id)
            if batch.processing_status != "ended":
                return None
            for entry in self._client.messages.batches.results(batch_id):
                answers[str(entry.custom_id)] = _batch_answer(entry)
        except anthropic.APIError as error:
            raise _stage_error(error) from error
        except httpx2.TransportError as error:
            raise StageError("model_unavailable", retryable=True) from error
        return answers


def _batch_answer(entry: Any) -> BatchAnswer:
    outcome = entry.result
    if outcome.type == "succeeded":
        purpose = str(entry.custom_id).rpartition("-")[2]
        try:
            return BatchAnswer(result=read_message(outcome.message, purpose, batch=True))
        except StageError as error:
            return BatchAnswer(error=error.code, retryable=error.retryable)
    if outcome.type == "errored":
        kind = getattr(getattr(outcome.error, "error", None), "type", None)
        if kind == "invalid_request_error":
            return BatchAnswer(error="model_rejected_request")
        return BatchAnswer(error="model_unavailable", retryable=True)
    # Expired after a day unanswered, or cancelled: asking again may succeed.
    return BatchAnswer(error=f"batch_{outcome.type}", retryable=True)
