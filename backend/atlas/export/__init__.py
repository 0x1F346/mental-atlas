"""Export and restore (M19; plan v2 section 9.13, v1 "Later phases").

A full export is one archive: a manifest, one JSON Lines file per table, the
vocabulary file, the original media and the raw provider responses. It holds
everything, deleted rows included, and restores into an empty instance.
"""
