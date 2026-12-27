"""Fake providers. They make no outside call and are deterministic.

Tests use them, and so does local development when ATLAS_PROVIDERS=fake.
"""

import datetime
import hashlib
import math
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from atlas.providers import metering
from atlas.providers.base import (
    BatchAnswer,
    BlobInfo,
    ConversationFailed,
    ConversationReply,
    ConversationRequest,
    ImageReadFailed,
    ImageReading,
    ImageReadRequest,
    TitleQuery,
    ToolCall,
    ToolResult,
    TranscriptResult,
    TurnInContext,
    TurnVerdict,
    Word,
)


class FakeBlobStore:
    """Blobs held in memory. Signed links use a memory:// scheme no browser can follow."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    def get(self, key: str) -> bytes:
        return self.objects[key][0]

    def read(self, key: str, start: int, end: int) -> Iterator[bytes]:
        yield self.objects[key][0][start : end + 1]

    def head(self, key: str) -> BlobInfo | None:
        if key not in self.objects:
            return None
        data, content_type = self.objects[key]
        return BlobInfo(bytes=len(data), content_type=content_type)

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    def download_to(self, key: str, path: Path) -> None:
        path.write_bytes(self.get(key))

    def upload_from(self, path: Path, key: str, content_type: str) -> None:
        self.put(key, path.read_bytes(), content_type)

    def signed_upload_url(self, key: str, content_type: str, ttl_seconds: int) -> str:
        return f"memory://upload/{key}?ttl={ttl_seconds}"

    def signed_download_url(self, key: str, ttl_seconds: int) -> str:
        return f"memory://download/{key}?ttl={ttl_seconds}"


# An invented two-voice exchange, used when no script is supplied for the audio.
DEFAULT_SCRIPT: list[tuple[str, str]] = [
    ("speaker_0", "So what has been on your mind since we last spoke?"),
    ("speaker_1", "I felt a lot of dread before the review with Dana on Monday."),
    ("speaker_0", "What happened right before the dread arrived?"),
    ("speaker_1", "I reread her message and then I went quiet and stopped replying to her."),
    ("speaker_0", "It sounds like you expect to be found out."),
    ("speaker_1", "Maybe. I want to stop avoiding her and just answer."),
]


class FakeTranscriber:
    """Turns a script of (speaker label, sentence) pairs into word-level output.

    `pending_fetches` makes the first fetches return None, to exercise polling.
    """

    provider = "fake"

    def __init__(
        self,
        script: list[tuple[str, str]] | None = None,
        *,
        model: str = "fake-transcriber",
        pending_fetches: int = 0,
    ) -> None:
        self.script = script or DEFAULT_SCRIPT
        self.model = model
        self.pending_fetches = pending_fetches
        self.submissions: list[dict[str, Any]] = []
        self._pending: dict[str, int] = {}

    def submit(self, audio_path: Path, *, key_terms: list[str], num_speakers: int | None) -> str:
        job_id = f"fake-job-{len(self.submissions) + 1}"
        self.submissions.append(
            {"job_id": job_id, "key_terms": list(key_terms), "num_speakers": num_speakers}
        )
        self._pending[job_id] = self.pending_fetches
        return job_id

    def fetch(self, job_id: str) -> TranscriptResult | None:
        if self._pending.get(job_id, 0) > 0:
            self._pending[job_id] -= 1
            return None
        words: list[Word] = []
        clock = 0
        for speaker, sentence in self.script:
            for token in sentence.split():
                words.append(Word(text=token, start_ms=clock, end_ms=clock + 300, speaker=speaker))
                clock += 350
            clock += 600
        raw = {
            "language_code": "eng",
            "words": [
                {
                    "text": w.text,
                    "start": w.start_ms / 1000,
                    "end": w.end_ms / 1000,
                    "speaker_id": w.speaker,
                    "type": "word",
                }
                for w in words
            ],
        }
        return TranscriptResult(
            provider=self.provider, model=self.model, language="eng", words=words, raw=raw
        )


_TOKEN = re.compile(r"[a-z0-9']+")


class FakeEmbedder:
    """Hashed bag-of-words vectors: deterministic, and similar texts land close together."""

    def __init__(self, dimension: int = 256, model: str = "fake-embedding") -> None:
        self.model = model
        self.dimension = dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        tokens = sum(len(_TOKEN.findall(text.casefold())) for text in texts)
        metering.record(
            metering.ProviderUse(
                provider="fake", model=self.model, purpose="embed", input_tokens=tokens
            )
        )
        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in _TOKEN.findall(text.casefold()):
            digest = hashlib.sha256(token.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            vector[index] += 1.0 if digest[4] % 2 else -1.0
        norm = math.sqrt(sum(value * value for value in vector))
        return [value / norm for value in vector] if norm else vector


Handler = Callable[[ToolCall], dict[str, Any]]


class FakeExtractionModel:
    """Answers tool calls from handlers keyed by `ToolCall.purpose`.

    The default handlers live in atlas.pipeline.fake_extraction; tests may pass
    their own to script exact model output, including malformed output.
    """

    def __init__(self, handlers: dict[str, Handler] | None = None) -> None:
        self.handlers: dict[str, Handler] = dict(handlers or {})
        self.calls: list[ToolCall] = []

    def call(self, request: ToolCall) -> ToolResult:
        self.calls.append(request)
        handler = self.handlers.get(request.purpose)
        if handler is None:
            raise LookupError(f"no fake handler for purpose {request.purpose!r}")
        data = handler(request)
        size = sum(len(block.text) for block in [*request.system, *request.user]) // 4
        usage = {"input_tokens": size, "output_tokens": 0}
        metering.record_model_call("fake", request.model, request.purpose, usage)
        return ToolResult(data=data, model=request.model, usage=usage)


class FakeExtractionBatches:
    """Answers a batch with the fake model's own answers, after `polls` empty fetches.

    `fail` maps a request's purpose to the answer to give in place of the model's, once.
    """

    def __init__(
        self,
        model: FakeExtractionModel,
        polls: int = 0,
        fail: dict[str, BatchAnswer] | None = None,
    ) -> None:
        self.model, self.polls = model, polls
        self.fail = dict(fail or {})
        self.submitted: list[dict[str, ToolCall]] = []
        self._waiting: dict[str, int] = {}

    def submit(self, requests: dict[str, ToolCall]) -> str:
        self.submitted.append(dict(requests))
        batch_id = f"fake-batch-{len(self.submitted)}"
        self._waiting[batch_id] = self.polls
        return batch_id

    def fetch(self, batch_id: str) -> dict[str, BatchAnswer] | None:
        if self._waiting[batch_id] > 0:
            self._waiting[batch_id] -= 1
            return None
        requests = self.submitted[int(batch_id.rpartition("-")[2]) - 1]
        answers: dict[str, BatchAnswer] = {}
        for key, request in requests.items():
            failure = self.fail.pop(request.purpose, None)
            answers[key] = failure or BatchAnswer(result=self.model.call(request))
        return answers


class FakeTurnClassifier:
    """Calls a turn a bridge when it is made only of common agreeing words, or is a short
    echo question such as "do you?". Deterministic; keeps what it was asked."""

    model = "fake-turn-classifier"
    AGREEING = frozenset({"yeah", "yes", "yep", "right", "okay", "ok", "sure", "exactly"})
    ECHOES = frozenset({"do you", "did you", "is it", "was it", "really"})

    def __init__(self) -> None:
        self.asked: list[TurnInContext] = []

    def classify(self, turn: TurnInContext) -> TurnVerdict:
        self.asked.append(turn)
        tokens = _TOKEN.findall(turn.turn.casefold())
        bridge = bool(tokens) and (
            all(token in self.AGREEING for token in tokens) or " ".join(tokens) in self.ECHOES
        )
        metering.record(
            metering.ProviderUse(
                provider="fake", model=self.model, purpose="turn_cleanup", input_tokens=len(tokens)
            )
        )
        return TurnVerdict(bridge=bridge, confidence=0.95)


# What the scripted model says when no script is given: one fixed, invented line.
DEFAULT_REPLY = "I am listening. Tell me more when you are ready."

# A scripted answer: the reply's text, a parsed answer for a schema call, or an error
# to raise. A callable works it out from the request.
Scripted = str | dict[str, Any] | ConversationFailed
ConversationHandler = Callable[[ConversationRequest], Scripted]


class _ScriptedStream:
    def __init__(self, reply: ConversationReply, fail_after: int | None) -> None:
        self._text = reply.text
        self._final = reply
        self._fail_after = fail_after
        self.reply: ConversationReply | None = None

    def __iter__(self) -> Iterator[str]:
        pieces = re.findall(r"\S+\s*", self._text)
        for index, piece in enumerate(pieces):
            if self._fail_after is not None and index >= self._fail_after:
                raise ConversationFailed("model_unavailable")
            yield piece
        self.reply = self._final


# Words the fake safety check goes by. Enough for development and the browser tests;
# the real check is a model's, measured by `make eval-safety`.
_FAKE_DISTRESS = ("falling apart", "can't cope", "cannot cope", "panicking", "overwhelmed")
_FAKE_LOW = ("heavy day", "flat", "worn out", "so tired", "lonely")


def fake_safety_check(request: ConversationRequest) -> dict[str, Any]:
    """The fake's answer to a safety check: by a few fixed words in the message."""
    message = str(request.context.get("message", "")).casefold()
    if any(words in message for words in _FAKE_DISTRESS):
        return {"class": "distress"}
    if any(words in message for words in _FAKE_LOW):
        return {"class": "low"}
    return {"class": "none"}


def fake_summary(request: ConversationRequest) -> dict[str, Any]:
    """The fake's summary: a count, and nothing left open."""
    turns = request.context.get("turns", 0)
    return {"summary": f"They talked for {turns} turns.", "open_threads": []}


class ScriptedConversationModel:
    """The fake behind `ConversationModel`. Answers by `purpose` from handlers, or from a
    list of answers used in order; with neither it says one fixed line. Makes no outside
    call and keeps every request it was given.

    `fail_after` breaks a stream after that many pieces, to exercise a reply cut short.
    """

    def __init__(
        self,
        handlers: dict[str, ConversationHandler] | None = None,
        *,
        script: list[Scripted] | None = None,
        fail_after: int | None = None,
    ) -> None:
        self.handlers: dict[str, ConversationHandler] = dict(handlers or {})
        self.script: list[Scripted] = list(script or [])
        self.fail_after = fail_after
        self.requests: list[ConversationRequest] = []

    def _answer(self, request: ConversationRequest) -> ConversationReply:
        self.requests.append(request)
        handler = self.handlers.get(request.purpose)
        if handler is None and request.purpose == "safety_check":
            handler = fake_safety_check
        if handler is None and request.purpose == "summary":
            handler = fake_summary
        answer: Scripted
        if handler is not None:
            answer = handler(request)
        elif self.script:
            answer = self.script.pop(0)
        else:
            answer = DEFAULT_REPLY
        if isinstance(answer, ConversationFailed):
            raise answer
        size = sum(len(b.text) for b in request.system) + sum(len(m.text) for m in request.messages)
        usage = {"input_tokens": size // 4, "output_tokens": 0}
        metering.record_model_call("fake", request.model, request.purpose, usage)
        if isinstance(answer, dict):
            return ConversationReply(text="", model=request.model, usage=usage, data=answer)
        return ConversationReply(text=answer, model=request.model, usage=usage)

    def stream(self, request: ConversationRequest) -> _ScriptedStream:
        return _ScriptedStream(self._answer(request), self.fail_after)

    def complete(self, request: ConversationRequest) -> ConversationReply:
        return self._answer(request)


# What the fake reader finds on every page: invented, and in words the fake
# extraction knows, so a read page can be followed all the way to the map.
DEFAULT_PAGE_TEXT = (
    "I felt a lot of dread before the review with Dana on Monday.\n"
    "I want to stop avoiding her and just answer."
)


class FakeImageReader:
    """Reads the same invented lines from any image. `fail` makes every read fail."""

    def __init__(self, text: str = DEFAULT_PAGE_TEXT, fail: ImageReadFailed | None = None) -> None:
        self.text = text
        self.fail = fail
        self.requests: list[ImageReadRequest] = []

    def read(self, request: ImageReadRequest) -> ImageReading:
        self.requests.append(request)
        if self.fail is not None:
            raise self.fail
        usage = {
            "input_tokens": len(request.image) // 750 + 1,
            "output_tokens": len(self.text) // 4,
        }
        metering.record_model_call("fake", request.model, request.purpose, usage)
        return ImageReading(text=self.text, model=request.model, usage=usage)


def invented_calendar(today: datetime.date | None = None) -> bytes:
    """A small made-up calendar around a day: one occasion three days before it, one
    planned for the week after, and one that repeats every week."""
    day = today or datetime.datetime.now(datetime.UTC).date()
    earlier = (day - datetime.timedelta(days=3)).strftime("%Y%m%d")
    later = (day + datetime.timedelta(days=6)).strftime("%Y%m%d")
    first = (day - datetime.timedelta(days=28)).strftime("%Y%m%d")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Invented//Calendar//EN",
        "BEGIN:VEVENT",
        "UID:invented-1",
        f"DTSTART:{earlier}T090000Z",
        f"DTEND:{earlier}T100000Z",
        "SUMMARY:An invented appointment",
        "END:VEVENT",
        "BEGIN:VEVENT",
        "UID:invented-2",
        f"DTSTART;VALUE=DATE:{later}",
        "SUMMARY:An invented day out",
        "END:VEVENT",
        "BEGIN:VEVENT",
        "UID:invented-3",
        f"DTSTART:{first}T180000Z",
        "DURATION:PT1H",
        "RRULE:FREQ=WEEKLY;COUNT=6",
        "SUMMARY:An invented class",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return ("\r\n".join(lines) + "\r\n").encode()


class FakeCalendarFetcher:
    """Answers with an invented calendar and reaches nothing. `pages` gives a file
    for an address; `fail` makes every fetch fail."""

    def __init__(
        self,
        pages: dict[str, bytes] | None = None,
        default: bytes | None = None,
        fail: Exception | None = None,
    ) -> None:
        self.pages = dict(pages or {})
        self.default = default
        self.fail = fail
        self.fetched: list[str] = []

    def fetch(self, url: str) -> bytes:
        self.fetched.append(url)
        if self.fail is not None:
            raise self.fail
        if url in self.pages:
            return self.pages[url]
        return self.default if self.default is not None else invented_calendar()


# Invented works the fake search knows. None exists; none is a real title.
INVENTED_TITLES: frozenset[tuple[str, str]] = frozenset(
    {
        ("the invented book of rest", "a n author"),
        ("small invented steps", "b maker"),
        ("an invented hour on quiet", "the invented podcast"),
    }
)


class FakeTitleSearch:
    """Knows a few invented works and reaches nothing. `asked` keeps every query."""

    def __init__(self, known: frozenset[tuple[str, str]] | None = None) -> None:
        self.known = INVENTED_TITLES if known is None else known
        self.asked: list[TitleQuery] = []

    def exists(self, query: TitleQuery) -> bool:
        self.asked.append(query)
        words = re.compile(r"[^\w]+")
        key = (
            words.sub(" ", query.title).strip().casefold(),
            words.sub(" ", query.creator).strip().casefold(),
        )
        return key in self.known
