"""What each provider call used, collected so its cost can be shown.

An adapter reports every call it makes with `record`. The worker collects the
reports made while one job runs and stores them, also when the job fails, so the
cost of a source includes failed and repeated attempts. Outside a collection
`record` does nothing.

A report carries counts only: never text, quotes or model output.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderUse:
    provider: str
    model: str
    purpose: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    audio_ms: int = 0
    # Transcription with key terms is billed at a higher rate.
    key_terms: bool = False
    # Answered through the provider's batch interface, at its lower price.
    batch: bool = False


_collected: ContextVar[list[ProviderUse] | None] = ContextVar("atlas_provider_uses", default=None)


def record(use: ProviderUse) -> None:
    uses = _collected.get()
    if uses is not None:
        uses.append(use)


def record_model_call(
    provider: str, model: str, purpose: str, usage: dict[str, int], *, batch: bool = False
) -> None:
    """Report a language-model call from the usage counts its response carried."""
    record(
        ProviderUse(
            provider=provider,
            model=model,
            purpose=purpose,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            cache_read_tokens=usage.get("cache_read_input_tokens", 0),
            cache_write_tokens=usage.get("cache_creation_input_tokens", 0),
            batch=batch,
        )
    )


@contextmanager
def collecting() -> Iterator[list[ProviderUse]]:
    """Collect every call reported inside the block, in order."""
    uses: list[ProviderUse] = []
    token = _collected.set(uses)
    try:
        yield uses
    finally:
        _collected.reset(token)
