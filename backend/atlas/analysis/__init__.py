"""Analysis jobs (plan v2 M17; design in plan v1 under "Later phases").

Each job reads one user's live graph through `GraphStore` and writes derived data:
themes, patterns, tensions and blind spots. Derived data is never evidence and never
part of the graph the map, matching and Ljós read. Every derived item cites the
concepts it rests on, and each run of a job replaces what its earlier run wrote.
"""
