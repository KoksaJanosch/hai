"""Errors that carry only a safe code, never input text."""


class HaiError(Exception):
    """A failure identified by a fixed code and, optionally, a fixed source name."""

    def __init__(self, code: str, source: str | None = None) -> None:
        self.code = code
        self.source = source
        super().__init__(code if source is None else f"{code} ({source})")
