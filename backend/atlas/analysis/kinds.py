"""The analysis jobs there are, by name, in the order they are queued."""

from atlas.analysis import blind_spots, patterns, tensions, themes
from atlas.analysis.base import Analysis

KINDS: dict[str, Analysis] = {
    "themes": themes.run,
    "patterns": patterns.run,
    "tensions": tensions.run,
    "blind_spots": blind_spots.run,
}
