"""Importers for body signals: each reads one kind of file of the owner's."""

from atlas.signals.importers.apple_health import AppleHealthImporter
from atlas.signals.importers.base import Reading, SignalImporter, Unreadable
from atlas.signals.importers.csv_file import CsvImporter

IMPORTERS: dict[str, SignalImporter] = {
    AppleHealthImporter.name: AppleHealthImporter(),
    CsvImporter.name: CsvImporter(),
}

__all__ = ["IMPORTERS", "Reading", "SignalImporter", "Unreadable"]
