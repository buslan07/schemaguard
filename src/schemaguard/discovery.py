"""Turning command-line paths into the list of files to check."""

from collections.abc import Iterable, Iterator
from pathlib import Path

from pathspec import GitIgnoreSpec


def find_files(paths: Iterable[Path], *, exclude: Iterable[str], root: Path) -> list[Path]:
    """Expand directories to ``*.sql`` files and drop duplicates and excluded files.

    ``exclude`` uses .gitignore syntax relative to ``root``. It also applies to files
    named explicitly, because tools like pre-commit pass every changed file.
    """
    root = root.resolve()
    spec = GitIgnoreSpec.from_lines(exclude)
    result: dict[Path, None] = {}
    for path in _expand(paths):
        absolute = path.resolve()
        relative = display_path(absolute, root)
        if not (absolute.is_relative_to(root) and spec.match_file(relative)):
            result.setdefault(absolute)
    return list(result)


def _expand(paths: Iterable[Path]) -> Iterator[Path]:
    for path in paths:
        if path.is_dir():
            yield from sorted(
                file for file in path.rglob("*") if file.suffix.lower() == ".sql" and file.is_file()
            )
        else:
            yield path


def display_path(path: Path, base: Path) -> str:
    """A path relative to ``base`` if possible, always with forward slashes."""
    return (path.relative_to(base) if path.is_relative_to(base) else path).as_posix()
