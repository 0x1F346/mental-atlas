"""The analysis jobs there are, by name, in the order they are queued."""

from atlas.analysis import patterns, themes
from atlas.analysis.base import Analysis

KINDS: dict[str, Analysis] = {"themes": themes.run, "patterns": patterns.run}
