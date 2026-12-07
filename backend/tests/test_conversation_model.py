"""The conversation model: the Claude adapter against a stub client, and the scripted
fake. No live call."""

from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest

from atlas.providers import metering
from atlas.providers.anthropic_conversation import AnthropicConversationModel
from atlas.providers.base import (
    ChatMessage,
    ConversationFailed,
    ConversationRequest,
    TextBlock,
)
from atlas.providers.fakes import DEFAULT_REPLY, ScriptedConversationModel

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["label"],
    "properties": {"label": {"type": "string", "maxLength": 20}},
}


def request(**more: Any) -> ConversationRequest:
    return ConversationRequest(
        model="invented-model",
        system=[TextBlock("Standing instructions.", cache=True), TextBlock("State: listening.")],
        messages=[
            ChatMessage("owner", "An invented first line."),
            ChatMessage("ljos", "An invented answer."),
            ChatMessage("owner", "An invented second line."),
        ],
        **more,
    )


def final(text: str, stop_reason: str = "end_turn") -> Any:
    return SimpleNamespace(
        content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text=text)],
        stop_reason=stop_reason,
        model="invented-model-0001",
        usage=SimpleNamespace(
            input_tokens=40,
            output_tokens=9,
            cache_read_input_tokens=30,
            cache_creation_input_tokens=0,
        ),
    )


class StubStream:
    def __init__(self, pieces: list[str], message: Any, fail: Exception | None) -> None:
        self._pieces, self._message, self._fail = pieces, message, fail

    def __enter__(self) -> "StubStream":
        if self._fail is not None and not self._pieces:
            raise self._fail
        return self

    def __exit__(self, *_: object) -> None:
        return None

    @property
    def text_stream(self) -> Any:
        yield from self._pieces
        if self._fail is not None:
            raise self._fail

    def get_final_message(self) -> Any:
        return self._message


class StubClient:
    def __init__(
        self, pieces: list[str], message: Any = None, fail: Exception | None = None
    ) -> None:
        self.calls: list[dict[str, Any]] = []
        outer = self

        class Messages:
            def stream(self, **params: Any) -> StubStream:
                outer.calls.append(params)
                return StubStream(pieces, message, fail)

        self.messages = Messages()


def status_error(status: int) -> anthropic.APIStatusError:
    response = httpx2.Response(status, request=httpx2.Request("POST", "https://example.invalid"))
    return anthropic.APIStatusError("invented", response=response, body=None)


def test_a_reply_is_streamed_piece_by_piece_and_metered() -> None:
    client = StubClient(["Good ", "to ", "hear."], final("Good to hear."))
    model = AnthropicConversationModel(None, client=client)
    with metering.collecting() as uses:
        stream = model.stream(request(max_tokens=300))
        assert stream.reply is None
        pieces = list(stream)
    assert pieces == ["Good ", "to ", "hear."]
    assert stream.reply is not None and stream.reply.text == "Good to hear."
    assert stream.reply.model == "invented-model-0001"
    assert [(u.provider, u.purpose, u.output_tokens) for u in uses] == [("anthropic", "reply", 9)]

    sent = client.calls[0]
    assert sent["model"] == "invented-model" and sent["max_tokens"] == 300
    # The owner speaks as the user and Ljós as the assistant; the standing block is cached.
    assert [m["role"] for m in sent["messages"]] == ["user", "assistant", "user"]
    assert sent["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in sent["system"][1]
    assert "output_config" not in sent


def test_a_schema_call_returns_parsed_data_without_unsupported_constraints() -> None:
    client = StubClient([], final('{"label": "none"}'))
    model = AnthropicConversationModel(None, client=client)
    reply = model.complete(request(schema=SCHEMA, purpose="safety_check", timeout=8.0))
    assert reply.data == {"label": "none"} and reply.text == ""
    sent = client.calls[0]
    schema = sent["output_config"]["format"]["schema"]
    assert "maxLength" not in schema["properties"]["label"]
    assert sent["timeout"] == 8.0


@pytest.mark.parametrize(
    ("text", "stop_reason", "code"),
    [
        ("not json", "end_turn", "model_output_invalid"),
        ('{"label": "no', "max_tokens", "model_output_truncated"),
        ("", "refusal", "model_refused"),
    ],
)
def test_a_bad_schema_answer_fails_with_a_code(text: str, stop_reason: str, code: str) -> None:
    model = AnthropicConversationModel(None, client=StubClient([], final(text, stop_reason)))
    with pytest.raises(ConversationFailed) as raised:
        model.complete(request(schema=SCHEMA))
    assert raised.value.code == code


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (status_error(401), "model_auth_failed"),
        (status_error(429), "model_unavailable"),
        (status_error(529), "model_unavailable"),
        (status_error(400), "model_rejected_request"),
        (
            anthropic.APITimeoutError(httpx2.Request("POST", "https://example.invalid")),
            "model_timeout",
        ),
    ],
)
def test_provider_errors_become_codes_for_both_kinds_of_call(error: Exception, code: str) -> None:
    model = AnthropicConversationModel(None, client=StubClient([], fail=error))
    with pytest.raises(ConversationFailed) as raised:
        model.complete(request())
    assert raised.value.code == code
    with pytest.raises(ConversationFailed) as raised:
        list(model.stream(request()))
    assert raised.value.code == code


def test_a_stream_that_breaks_midway_fails_after_the_pieces_it_gave() -> None:
    client = StubClient(["Half "], fail=status_error(500))
    stream = AnthropicConversationModel(None, client=client).stream(request())
    seen: list[str] = []
    with pytest.raises(ConversationFailed):
        for piece in stream:
            seen.append(piece)
    assert seen == ["Half "] and stream.reply is None


def test_the_scripted_fake_says_one_fixed_line_by_default() -> None:
    fake = ScriptedConversationModel()
    stream = fake.stream(request())
    assert "".join(stream) == DEFAULT_REPLY
    assert stream.reply is not None and stream.reply.text == DEFAULT_REPLY
    assert fake.requests[0].messages[-1].text == "An invented second line."


def test_the_scripted_fake_follows_a_script_then_handlers_by_purpose() -> None:
    fake = ScriptedConversationModel(
        {"safety_check": lambda _: {"label": "low"}},
        script=["First scripted reply.", ConversationFailed("model_unavailable")],
    )
    assert fake.complete(request()).text == "First scripted reply."
    with pytest.raises(ConversationFailed):
        fake.complete(request())
    assert fake.complete(request(purpose="safety_check", schema=SCHEMA)).data == {"label": "low"}
    assert fake.complete(request()).text == DEFAULT_REPLY


def test_the_scripted_fake_can_break_a_stream_midway() -> None:
    stream = ScriptedConversationModel(script=["one two three"], fail_after=2).stream(request())
    seen: list[str] = []
    with pytest.raises(ConversationFailed):
        for piece in stream:
            seen.append(piece)
    assert seen == ["one ", "two "] and stream.reply is None
