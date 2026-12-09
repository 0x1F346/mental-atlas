"""Why export work was refused."""


class Refused(Exception):
    """Work that cannot be done, however often it is tried. Carries a code, never content."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
