"""The shape of the bad-day plan, and reading it for a scripted reply.

The plan is the owner's own writing (plan v2 section 8.8). It is plain data: reading
it needs no model and no provider, so it is there when everything else is down. The
companion only ever reads it.
"""

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import SafetyPlan

MAX_ITEMS = 20
MAX_CHARS = 300


def _clean(value: str) -> str:
    return " ".join(value.split())


class Contact(BaseModel):
    name: str = Field(max_length=MAX_CHARS)
    # A phone number, an address, "the flat upstairs": whatever the owner wrote.
    how_to_reach: str = Field(default="", max_length=MAX_CHARS)

    @field_validator("name", "how_to_reach")
    @classmethod
    def tidy(cls, value: str) -> str:
        return _clean(value)


class PlanSections(BaseModel):
    what_helps: list[str] = Field(default_factory=list, max_length=MAX_ITEMS)
    what_to_avoid: list[str] = Field(default_factory=list, max_length=MAX_ITEMS)
    people: list[Contact] = Field(default_factory=list, max_length=MAX_ITEMS)
    professionals: list[Contact] = Field(default_factory=list, max_length=MAX_ITEMS)
    # Entered by the owner for their own country and checked by them. Never pre-filled.
    crisis_lines: list[Contact] = Field(default_factory=list, max_length=MAX_ITEMS)

    @field_validator("what_helps", "what_to_avoid")
    @classmethod
    def tidy_lines(cls, value: list[str]) -> list[str]:
        lines = [_clean(line) for line in value]
        if any(len(line) > MAX_CHARS for line in lines):
            raise ValueError("a line is too long")
        return [line for line in lines if line]

    @field_validator("people", "professionals", "crisis_lines")
    @classmethod
    def named_only(cls, value: list[Contact]) -> list[Contact]:
        return [contact for contact in value if contact.name]

    @property
    def is_empty(self) -> bool:
        return not any(getattr(self, name) for name in type(self).model_fields)


def read_plan(session: Session) -> PlanSections:
    """The owner's plan, or an empty one. Stored sections that no longer fit the shape
    are left out rather than failing: the plan must always be readable."""
    stored = session.scalar(select(SafetyPlan.sections)) or {}
    try:
        return PlanSections.model_validate(stored)
    except ValueError:
        kept = {}
        for name in PlanSections.model_fields:
            try:
                kept[name] = getattr(
                    PlanSections.model_validate({name: stored.get(name, [])}), name
                )
            except ValueError:
                continue
        return PlanSections(**kept)
