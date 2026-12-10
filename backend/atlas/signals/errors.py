"""A refusal from the signals pages. Carries a code and a message, never content."""


class SignalError(Exception):
    def __init__(self, code: str, message: str, *, status: int = 422) -> None:
        super().__init__(code)
        self.code, self.message, self.status = code, message, status
