from typing import Literal

ParseErrorCode = Literal[
    "unsupported_mime",
    "too_large",
    "too_many_pages",
    "parse_timeout",
    "parse_failed",
]


class ParseError(Exception):
    """A source could not be ingested; carries a stable code for the source's error state."""

    def __init__(self, code: ParseErrorCode, message: str) -> None:
        super().__init__(message)
        self.code: ParseErrorCode = code
        self.message = message
