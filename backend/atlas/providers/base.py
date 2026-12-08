"""Interfaces for every outside provider (design rule 6).

The pipeline depends only on these protocols. Each has one real adapter and one
fake; tests and local development without keys use the fakes.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

# --- Blob storage -----------------------------------------------------------


@dataclass(frozen=True)
class BlobInfo:
    bytes: int
    content_type: str | None


class BlobStore(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    def head(self, key: str) -> BlobInfo | None: ...
    def delete(self, key: str) -> None: ...
    def download_to(self, key: str, path: Path) -> None: ...
    def upload_from(self, path: Path, key: str, content_type: str) -> None: ...
    def signed_upload_url(self, key: str, content_type: str, ttl_seconds: int) -> str: ...
    def signed_download_url(self, key: str, ttl_seconds: int) -> str: ...


# --- Transcription ----------------------------------------------------------


@dataclass(frozen=True)
class Word:
    text: str
    start_ms: int
    end_ms: int
    speaker: str


@dataclass(frozen=True)
class TranscriptResult:
    provider: str
    model: str
    language: str | None
    words: list[Word]
    # The provider's response, kept so results can be re-derived without paying again.
    raw: dict[str, Any]


class Transcriber(Protocol):
    """Submit-then-fetch, so the worker never holds a connection open for a long file.

    An adapter whose provider answers directly may finish the work in `submit` and
    return the result from the first `fetch`.
    """

    provider: str

    def submit(
        self, audio_path: Path, *, key_terms: list[str], num_speakers: int | None
    ) -> str: ...

    def fetch(self, job_id: str) -> TranscriptResult | None:
        """The transcript, or None while the provider is still working."""
        ...


# --- Extraction model -------------------------------------------------------


@dataclass(frozen=True)
class TextBlock:
    text: str
    # Marks the end of a prefix worth caching (the transcript, the vocabulary block).
    cache: bool = False


@dataclass(frozen=True)
class ToolCall:
    """One schema-constrained call: the model must answer through `tool`."""

    model: str
    system: list[TextBlock]
    user: list[TextBlock]
    tool: dict[str, Any]
    max_tokens: int = 8000
    # Names what the call is for, so a fake can answer without parsing prompts.
    purpose: str = ""
    context: dict[str, Any] = field(default_factory=dict)
    # Reasoning effort for this call; None leaves the model's own default.
    effort: str | None = None
    # False: a declined request is never answered by another model.
    fallbacks: bool = True


@dataclass(frozen=True)
class ToolResult:
    data: dict[str, Any]
    model: str
    usage: dict[str, int]


class ExtractionModel(Protocol):
    def call(self, request: ToolCall) -> ToolResult: ...


# --- Embeddings -------------------------------------------------------------


class Embedder(Protocol):
    model: str
    dimension: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


# --- Turn classifier --------------------------------------------------------


@dataclass(frozen=True)
class TurnInContext:
    """One short turn with the speech on either side of it, both by the other speaker."""

    before: str
    turn: str
    after: str


@dataclass(frozen=True)
class TurnVerdict:
    # A bridge only acknowledges or prompts ("yeah", "do you?"); a response says something.
    bridge: bool
    confidence: float


class TurnClassifier(Protocol):
    """Tells an acknowledgement from an answer, for turn cleanup."""

    model: str

    def classify(self, turn: TurnInContext) -> TurnVerdict: ...


class KeepEveryTurn:
    """The classifier used when none is configured: nothing is sent anywhere, and every
    turn the rules cannot settle is kept."""

    model = "none"

    def classify(self, turn: TurnInContext) -> TurnVerdict:
        return TurnVerdict(bridge=False, confidence=1.0)


# --- Conversation model -----------------------------------------------------


@dataclass(frozen=True)
class ChatMessage:
    # "owner" or "ljos". The adapter maps them to the provider's own role names.
    role: str
    text: str


@dataclass(frozen=True)
class ConversationRequest:
    """One call for the companion: a reply to stream, or a schema-constrained answer."""

    model: str
    system: list[TextBlock]
    messages: list[ChatMessage]
    max_tokens: int = 1024
    # Names what the call is for, so the scripted fake can answer without parsing prompts.
    purpose: str = "reply"
    context: dict[str, Any] = field(default_factory=dict)
    # A JSON schema the answer must follow. Only `complete` takes one.
    schema: dict[str, Any] | None = None
    # Seconds to wait for the whole answer; None leaves the adapter's default.
    timeout: float | None = None


@dataclass(frozen=True)
class ConversationReply:
    text: str
    model: str
    usage: dict[str, int]
    # The parsed answer when the request carried a schema, otherwise empty.
    data: dict[str, Any] = field(default_factory=dict)


class ConversationFailed(Exception):
    """The conversation model could not answer. Carries a code, never content."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class ConversationStream(Protocol):
    """Pieces of the reply's text as they arrive. After the last piece, `reply` holds
    the whole answer."""

    reply: ConversationReply | None

    def __iter__(self) -> Iterator[str]: ...


class ConversationModel(Protocol):
    """The only way from the companion to a language model (companion rules)."""

    def stream(self, request: ConversationRequest) -> ConversationStream: ...

    def complete(self, request: ConversationRequest) -> ConversationReply: ...


class NoConversationModel:
    """Stands in where no conversation model was given (the pipeline's own bundles)."""

    def stream(self, request: ConversationRequest) -> ConversationStream:
        raise ConversationFailed("conversation_model_not_configured")

    def complete(self, request: ConversationRequest) -> ConversationReply:
        raise ConversationFailed("conversation_model_not_configured")


# --- Image reader -----------------------------------------------------------


@dataclass(frozen=True)
class ImageReadRequest:
    """One photographed page to be read into text."""

    model: str
    # The instructions for reading: a versioned prompt file's text.
    system: str
    image: bytes
    media_type: str
    max_tokens: int = 8000
    purpose: str = "read_page"


@dataclass(frozen=True)
class ImageReading:
    text: str
    model: str
    usage: dict[str, int]


class ImageReadFailed(Exception):
    """The page could not be read. Carries a code, never content."""

    def __init__(self, code: str, *, retryable: bool = False) -> None:
        super().__init__(code)
        self.code, self.retryable = code, retryable


class ImageReader(Protocol):
    """The only way from a photographed page to its text (plan v2 section 9.3)."""

    def read(self, request: ImageReadRequest) -> ImageReading: ...


class NoImageReader:
    """Stands in where no image reader was given."""

    def read(self, request: ImageReadRequest) -> ImageReading:
        raise ImageReadFailed("image_reader_not_configured")


# --- Bundle -----------------------------------------------------------------


@dataclass(frozen=True)
class Providers:
    blobs: BlobStore
    transcriber: Transcriber
    extraction: ExtractionModel
    embedder: Embedder
    turn_classifier: TurnClassifier = field(default_factory=KeepEveryTurn)
    conversation: ConversationModel = field(default_factory=NoConversationModel)
    image_reader: ImageReader = field(default_factory=NoImageReader)
