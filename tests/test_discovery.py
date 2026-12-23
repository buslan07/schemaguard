from pathlib import Path

import pytest

from schemaguard.discovery import display_path, find_files


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    for name in (
        "b.sql",
        "a.SQL",
        "notes.md",
        "legacy/old.sql",
        "db/legacy.sql",
        "db/002.down.sql",
    ):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.touch()
    return tmp_path.resolve()


def names(tree: Path, *paths: str, exclude: tuple[str, ...] = ()) -> list[str]:
    found = find_files([tree / path for path in paths], exclude=exclude, root=tree)
    return [display_path(path, tree) for path in found]


def test_directories_are_searched_recursively_for_sql_files(tree: Path) -> None:
    assert set(names(tree, ".")) == {
        "a.SQL",
        "b.sql",
        "legacy/old.sql",
        "db/legacy.sql",
        "db/002.down.sql",
    }


def test_explicit_files_are_kept_whatever_their_extension(tree: Path) -> None:
    assert names(tree, "notes.md") == ["notes.md"]


def test_duplicates_are_removed(tree: Path) -> None:
    assert names(tree, "b.sql", "db/../b.sql", "db", "db/legacy.sql").count("b.sql") == 1
    assert names(tree, "db", "db/legacy.sql").count("db/legacy.sql") == 1


def test_exclude_uses_gitignore_patterns_and_covers_explicit_files(tree: Path) -> None:
    exclude = ("legacy/", "*.down.sql")
    assert set(names(tree, ".", exclude=exclude)) == {"a.SQL", "b.sql", "db/legacy.sql"}
    assert names(tree, "legacy/old.sql", exclude=exclude) == []


def test_files_outside_the_root_are_not_excluded(tree: Path) -> None:
    found = find_files([tree / "b.sql"], exclude=["*.sql"], root=tree / "db")
    assert found == [tree / "b.sql"]
    assert display_path(found[0], tree / "db") == (tree / "b.sql").as_posix()
