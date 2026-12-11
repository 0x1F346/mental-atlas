class LibraryError(Exception):
    """A request about the library that cannot be met. `code` is safe to log."""

    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status
