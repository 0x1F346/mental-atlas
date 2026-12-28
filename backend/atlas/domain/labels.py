"""The labels shown on a concept: what the owner set, and what follows from stored facts.

An Event has no time status of its own. Whether it is past or still tentative is
already stored as its `occurrence`, so it is shown from that and never stored twice.
"""

from collections.abc import Mapping
from typing import Any, Literal

from atlas.domain.generated.vocabulary import OWNER_ONLY_FIELDS, NodeType

TIME_STATUS = "time_status"
_FROM_OCCURRENCE = {"happened": "past", "planned": "tentative"}
TURNING_POINT = "turning_point"
_TURNING_POINT_READ = {"said": "turning_point_said", "suggested": "turning_point_suggested"}

# How something the owner no longer lives with came to be over.
type Over = Literal["past", "resolved", "reached", "dropped"]
_OVER: dict[str, dict[str, Over]] = {
    TIME_STATUS: {"past": "past", "resolved": "resolved"},
    "progress": {"reached": "reached", "dropped": "dropped"},
}


def labels_of(node_type: str, attributes: Mapping[str, Any]) -> dict[str, str]:
    try:
        typed = NodeType(node_type)
    except ValueError:
        return {}
    labels = {
        name: str(attributes[name])
        for name in sorted(OWNER_ONLY_FIELDS.get(typed, ()))
        if attributes.get(name)
    }
    if typed is NodeType.EVENT:
        derived = _FROM_OCCURRENCE.get(str(attributes.get("occurrence")))
        if derived:
            labels[TIME_STATUS] = derived
        # Until the owner has said, what the reader thought is shown as what it is.
        read = _TURNING_POINT_READ.get(str(attributes.get("life_turned")))
        if read and not attributes.get(TURNING_POINT):
            labels[TURNING_POINT] = read
        if labels.get(TURNING_POINT) == "not_a_turning_point":
            del labels[TURNING_POINT]
    return labels


def over_as(attributes: Mapping[str, Any]) -> Over | None:
    """How this is over, by the owner's word or a goal's progress; None while it is not.

    An event that has happened is not over in this sense: it is when something was, and
    what came of it may be very much alive.
    """
    for name, values in _OVER.items():
        found = values.get(str(attributes.get(name)))
        if found is not None:
            return found
    return None
