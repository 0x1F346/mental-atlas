"""The estimated cost of provider calls, from the counts stored with each call.

Prices come from settings (`ATLAS_PRICES`), keyed by model id, in US dollars:
`input`, `output`, `cache_read` and `cache_write` per million tokens, `audio_hour`
per hour of audio and `key_terms_hour` as the extra per hour when key terms were
sent. A model with no price is counted as unpriced, never as free. The in-repo fakes
make no outside call, so their calls cost nothing whatever model id they were given.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

FAKE_PROVIDER = "fake"
# A call answered through the provider's batch interface costs half, on every token
# count (Anthropic's published batch price, checked 2026-12-09).
BATCH_FACTOR = 0.5
MILLION = 1_000_000
HOUR_MS = 3_600_000

type Prices = dict[str, dict[str, float]]


class Counted(Protocol):
    """The counts of one provider call (a `ProviderCall` row or a `ProviderUse`)."""

    @property
    def provider(self) -> str: ...
    @property
    def model(self) -> str: ...
    @property
    def input_tokens(self) -> int: ...
    @property
    def output_tokens(self) -> int: ...
    @property
    def cache_read_tokens(self) -> int: ...
    @property
    def cache_write_tokens(self) -> int: ...
    @property
    def audio_ms(self) -> int: ...
    @property
    def key_terms(self) -> bool: ...
    @property
    def batch(self) -> bool: ...


@dataclass
class Spend:
    """Totals over a set of calls. `unpriced_calls` > 0 means `cost_usd` is a lower bound."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    audio_ms: int = 0
    cost_usd: float = 0.0
    unpriced_calls: int = 0


def call_cost(call: Counted, prices: Prices) -> float | None:
    """What one call cost, or None when its model has no price."""
    if call.provider == FAKE_PROVIDER:
        return 0.0
    rates = prices.get(call.model)
    if rates is None:
        return None
    tokens = (
        call.input_tokens * rates.get("input", 0.0)
        + call.output_tokens * rates.get("output", 0.0)
        + call.cache_read_tokens * rates.get("cache_read", 0.0)
        + call.cache_write_tokens * rates.get("cache_write", 0.0)
    ) / MILLION
    if call.batch:
        tokens *= BATCH_FACTOR
    hourly = rates.get("audio_hour", 0.0)
    if call.key_terms:
        hourly += rates.get("key_terms_hour", 0.0)
    return tokens + call.audio_ms * hourly / HOUR_MS


def total(calls: Iterable[Counted], prices: Prices) -> Spend:
    spend = Spend()
    for call in calls:
        spend.calls += 1
        spend.input_tokens += call.input_tokens
        spend.output_tokens += call.output_tokens
        spend.cache_read_tokens += call.cache_read_tokens
        spend.cache_write_tokens += call.cache_write_tokens
        spend.audio_ms += call.audio_ms
        cost = call_cost(call, prices)
        if cost is None:
            spend.unpriced_calls += 1
        else:
            spend.cost_usd += cost
    return spend
