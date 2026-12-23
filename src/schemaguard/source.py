"""Reading migration files and translating offsets into line and column numbers."""

from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path


class SourceError(Exception):
    """The file cannot be read as SQL text."""


@dataclass(frozen=True, slots=True)
class Span:
    """A half-open range of character offsets."""

    start: int
    end: int


@dataclass(frozen=True, slots=True)
class Position:
    """A 1-based line and column, counted in Unicode code points."""

    line: int
    column: int


@dataclass(frozen=True)
class SourceFile:
    """SQL text together with the path to show in reports."""

    path: str
    text: str
    _line_starts: list[int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        starts = [0]
        starts.extend(index + 1 for index, char in enumerate(self.text) if char == "\n")
        object.__setattr__(self, "_line_starts", starts)

    def position(self, offset: int) -> Position:
        line = bisect_right(self._line_starts, offset)
        return Position(line=line, column=offset - self._line_starts[line - 1] + 1)

    def line_span(self, offset: int) -> Span:
        """The whole line that contains the offset, with its line break."""
        line = self.position(offset).line
        starts = self._line_starts
        end = starts[line] if line < len(starts) else len(self.text)
        return Span(starts[line - 1], end)


def decode_sql(data: bytes) -> str:
    """Decode a migration, dropping a UTF-8 byte order mark if there is one."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise SourceError(f"not valid UTF-8 (byte {error.start})") from error
    # The PostgreSQL parser works on C strings: it would stop at a NUL character
    # and silently skip everything after it.
    if "\0" in text:
        raise SourceError("contains a NUL character")
    return text


def read_source(path: Path, display_path: str) -> SourceFile:
    try:
        data = path.read_bytes()
    except OSError as error:
        raise SourceError(f"cannot read file: {error.strerror or error}") from error
    return SourceFile(path=display_path, text=decode_sql(data))
