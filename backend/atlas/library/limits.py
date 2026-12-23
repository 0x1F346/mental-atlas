"""The kinds of work the library holds and how long a title may be. Kept apart from
the shelf so the recommendation job, which the worker loads, does not load the
pipeline's source code with it."""

KINDS = ("book", "article", "podcast", "video", "other")
MAX_TITLE_CHARS = 200
MAX_CREATOR_CHARS = 200
