"""Which model each stage uses for one run (M6F-T12, D-083).

A slot is one use of a Claude model. Settings hold the default for each slot; a source
can carry its own choice, made on upload or on "Extract again". Model ids come from
configuration: a choice is only accepted from the offered list.
"""

from dataclasses import asdict, dataclass
from typing import Any

from atlas.db.models import Source
from atlas.settings import Settings

SLOTS = ("speakers", "statements", "concepts", "match")
EFFORT_SLOTS = ("statements_effort", "concepts_effort")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# Where a source keeps its own choice, in `sources.metadata`.
METADATA_KEY = "models"


class InvalidChoice(ValueError):
    """A choice names a slot, a model or an effort that is not offered. Safe to show."""


@dataclass(frozen=True)
class ModelSet:
    """The model for every slot, and the effort of the two extraction calls."""

    speakers: str
    statements: str
    concepts: str
    match: str
    statements_effort: str
    concepts_effort: str
    # Whether a declined request may be answered by the provider's fallback model.
    fallbacks: bool = True

    def as_choice(self) -> dict[str, str]:
        values = asdict(self)
        return {key: str(values[key]) for key in (*SLOTS, *EFFORT_SLOTS)}


def defaults(settings: Settings) -> ModelSet:
    return ModelSet(
        speakers=settings.speakers_model or settings.small_model,
        statements=settings.statements_model or settings.extraction_model,
        concepts=settings.concepts_model or settings.extraction_model,
        match=settings.match_model or settings.small_model,
        statements_effort=settings.statements_effort or settings.extraction_effort,
        concepts_effort=settings.concepts_effort or settings.extraction_effort,
        fallbacks=settings.extraction_fallbacks,
    )


def validate_choice(settings: Settings, choice: dict[str, Any] | None) -> dict[str, str]:
    """A choice with only known slots, offered models and known efforts. Empty slots are
    dropped, so they follow the defaults."""
    cleaned: dict[str, str] = {}
    for key, value in (choice or {}).items():
        if value is None or value == "":
            continue
        if key in SLOTS:
            if value not in settings.model_choices:
                raise InvalidChoice(f"model not offered for {key}")
        elif key in EFFORT_SLOTS:
            if value not in EFFORTS:
                raise InvalidChoice(f"unknown effort for {key}")
        else:
            raise InvalidChoice("unknown model slot")
        cleaned[key] = str(value)
    return cleaned


def chosen(settings: Settings, choice: dict[str, Any] | None, **more: Any) -> ModelSet:
    """The defaults with a choice laid over them. A stored choice that is no longer
    offered falls back to the default for its slot."""
    base = asdict(defaults(settings))
    for key, value in (choice or {}).items():
        offered = (key in SLOTS and value in settings.model_choices) or (
            key in EFFORT_SLOTS and value in EFFORTS
        )
        if offered:
            base[key] = value
    return ModelSet(**{**base, **more})


def for_source(settings: Settings, source: Source) -> ModelSet:
    return chosen(settings, source.metadata_.get(METADATA_KEY))


def set_for_source(source: Source, choice: dict[str, str]) -> None:
    """Keep a validated choice on the source. An empty choice clears it."""
    metadata = {k: v for k, v in source.metadata_.items() if k != METADATA_KEY}
    if choice:
        metadata[METADATA_KEY] = choice
    source.metadata_ = metadata
