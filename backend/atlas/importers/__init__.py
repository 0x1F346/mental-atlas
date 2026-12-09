"""Importers for the owner's archives (M16-T1): one per format.

Each reads an archive the owner names and yields items; `run.import_items` turns every
item into a source that enters the pipeline where an upload of the same kind would.
The pipeline after that point is unchanged.
"""
