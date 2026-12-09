"""Claude adapter for the companion: a streamed reply, or a schema-constrained answer.

The same API conventions as the extraction adapter (checked 2026-11-25): structured
outputs through `output_config.format`, and every request streamed. No fallback model
is asked for here: the companion's fallback is a plain scripted line, decided in code.
"""

import json
from collections.abc import Iterator
from typing import Any

import anthropic

from atlas.providers import metering
from atlas.providers.anthropic_model import TRANSPORT_ERRORS, broke_midway, supported_schema
from atlas.providers.base import (
    ConversationFailed,
    ConversationReply,
    ConversationRequest,
)

PROVIDER_ROLES = {"owner": "user", "ljos": "assistant"}
_USAGE = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


def _failure(error: Exception) -> ConversationFailed:
    if isinstance(error, anthropic.APITimeoutError):
        return ConversationFailed("model_timeout")
    if isinstance(error, anthropic.APIStatusError):
        if error.status_code in (401, 403):
            return ConversationFailed("model_auth_failed")
        if error.status_code == 429 or error.status_code >= 500 or broke_midway(error):
            return ConversationFailed("model_unavailable")
        return ConversationFailed("model_rejected_request")
    return ConversationFailed("model_unavailable")


def _params(request: ConversationRequest) -> dict[str, Any]:
    params: dict[str, Any] = {
        "model": request.model,
        "max_tokens": request.max_tokens,
        "system": [
            {"type": "text", "text": block.text}
            | ({"cache_control": {"type": "ephemeral"}} if block.cache else {})
            for block in request.system
        ],
        "messages": [
            {"role": PROVIDER_ROLES[message.role], "content": message.text}
            for message in request.messages
        ],
    }
    if request.schema is not None:
        params["output_config"] = {
            "format": {"type": "json_schema", "schema": supported_schema(request.schema)}
        }
    if request.timeout is not None:
        params["timeout"] = request.timeout
    return params


def _finish(message: Any, purpose: str) -> ConversationReply:
    usage = {name: int(getattr(message.usage, name, 0) or 0) for name in _USAGE}
    # Reported before the checks: a refused or cut-off answer is still paid for.
    metering.record_model_call("anthropic", str(message.model), purpose, usage)
    if message.stop_reason == "refusal":
        raise ConversationFailed("model_refused")
    text = "".join(block.text for block in message.content if block.type == "text")
    return ConversationReply(text=text, model=str(message.model), usage=usage)


class _Stream:
    def __init__(self, client: Any, request: ConversationRequest) -> None:
        self._client = client
        self._request = request
        self.reply: ConversationReply | None = None

    def __iter__(self) -> Iterator[str]:
        try:
            with self._client.messages.stream(**_params(self._request)) as stream:
                for piece in stream.text_stream:
                    if piece:
                        yield piece
                message = stream.get_final_message()
        except (anthropic.APIError, *TRANSPORT_ERRORS) as error:
            raise _failure(error) from error
        self.reply = _finish(message, self._request.purpose)


class AnthropicConversationModel:
    def __init__(self, api_key: str | None, *, client: Any | None = None) -> None:
        self._client = client or anthropic.Anthropic(api_key=api_key, max_retries=2)

    def stream(self, request: ConversationRequest) -> _Stream:
        return _Stream(self._client, request)

    def complete(self, request: ConversationRequest) -> ConversationReply:
        try:
            with self._client.messages.stream(**_params(request)) as stream:
                message = stream.get_final_message()
        except (anthropic.APIError, *TRANSPORT_ERRORS) as error:
            raise _failure(error) from error
        reply = _finish(message, request.purpose)
        if request.schema is None:
            return reply
        if message.stop_reason == "max_tokens":
            raise ConversationFailed("model_output_truncated")
        try:
            data = json.loads(reply.text) if reply.text else None
        except json.JSONDecodeError:
            data = None
        if not isinstance(data, dict):
            raise ConversationFailed("model_output_invalid")
        return ConversationReply(text="", model=reply.model, usage=reply.usage, data=data)
