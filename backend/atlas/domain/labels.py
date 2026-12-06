"""The labels shown on a concept: what the owner set, and what follows from stored facts.

An Event has no time status of its own. Whether it is past or still tentative is
already stored as its `occurrence`, so it is shown from that and never stored twice.
"""

from collections.abc import Mapping
from typing import Any

from atlas.domain.generated.vocabulary import OWNER_ONLY_FIELDS, NodeType

TIME_STATUS = "time_status"
_FROM_OCCURRENCE = {"happened": "past", "planned": "tentative"}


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
    return labels
