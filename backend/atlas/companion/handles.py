"""Short handles for what a model may cite: atlas items (N1, R2, S3) and check-ins (C1).

The model is shown a handle for every item it may cite and must cite by handle. Code
turns a handle back into the item, so a citation of something that was never shown is
caught without trusting an id the model typed out (rule 14).
"""

import uuid
from dataclasses import dataclass, field

NODE, EDGE, STATEMENT = "node", "edge", "statement"
# A check-in: a signal the owner entered, the one thing outside the atlas he may cite.
CHECK_IN = "check_in"
_PREFIX = {NODE: "N", EDGE: "R", STATEMENT: "S", CHECK_IN: "C"}


@dataclass(frozen=True)
class Item:
    kind: str
    id: uuid.UUID
    # `hypothesis` for an inferred concept or relationship; a statement has none.
    status: str | None = None


@dataclass
class Handles:
    by_handle: dict[str, Item] = field(default_factory=dict)
    _by_item: dict[tuple[str, uuid.UUID], str] = field(default_factory=dict)

    def handle(self, kind: str, item_id: uuid.UUID, status: str | None = None) -> str:
        key = (kind, item_id)
        if key not in self._by_item:
            count = sum(1 for item in self.by_handle.values() if item.kind == kind) + 1
            name = f"{_PREFIX[kind]}{count}"
            self._by_item[key] = name
            self.by_handle[name] = Item(kind, item_id, status)
        return self._by_item[key]

    def get(self, handle: str) -> Item | None:
        return self.by_handle.get(handle.strip().strip("[]").upper())
