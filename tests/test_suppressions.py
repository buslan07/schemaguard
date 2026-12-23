import pytest

from schemaguard.config import Config
from schemaguard.linter import lint_source
from schemaguard.source import Position, SourceFile
from tests.helpers import lines


@pytest.mark.parametrize(
    "sql",
    [
        "-- schemaguard:ignore SG001\nDROP TABLE users;",
        "--schemaguard: ignore sg001 because it is unused\nDROP TABLE users;",
        "-- schemaguard:ignore SG001 -- old\n-- another comment\n\nDROP TABLE users;",
        "/* schemaguard:ignore SG001 */ DROP TABLE users;",
        "DROP TABLE users; -- schemaguard:ignore SG001",
        "DROP TABLE\n  users; -- schemaguard:ignore SG001",
        "-- schemaguard:ignore SG012, SG001: unused\nDROP TABLE users;",
        "-- schemaguard:ignore SG012 SG001\nDROP TABLE users;",
        "-- schemaguard:ignore SG001\nALTER TABLE t\n  DROP COLUMN a,\n  DROP COLUMN b;",
    ],
)
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_suppresses(sql: str, newline: str) -> None:
    assert lines("SG001", sql.replace("\n", newline)) == []


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("-- schemaguard:ignore SG002\nDROP TABLE users;", [2]),
        ("-- schemaguard:ignore SG001\nSELECT 1;\nDROP TABLE users;", [3]),
        ("DROP TABLE a; -- schemaguard:ignore SG001\nDROP TABLE b;", [2]),
        ("DROP TABLE a;\n-- schemaguard:ignore SG001", [1]),
        ("SELECT '-- schemaguard:ignore SG001';\nDROP TABLE a;", [2]),
        ("-- see also: schemaguard:ignore SG001\nDROP TABLE a;", [2]),
        ("ALTER TABLE t\n  DROP COLUMN a, -- schemaguard:ignore SG001\n  DROP COLUMN b;", [3]),
        ("ALTER TABLE t\n  -- schemaguard:ignore SG001\n  DROP COLUMN a,\n  DROP COLUMN b;", [4]),
    ],
)
def test_does_not_reach_further_than_documented(sql: str, expected: list[int]) -> None:
    assert lines("SG001", sql) == expected


def test_suppressed_findings_are_counted() -> None:
    sql = "-- schemaguard:ignore SG001\nALTER TABLE t DROP a, DROP b;"
    report = lint_source(SourceFile("a.sql", sql), Config(disable=frozenset({"SG012"})))
    assert report.findings == ()
    assert report.suppressed == 2


@pytest.mark.parametrize(
    "comment",
    [
        "-- schemaguard:ignore",
        "-- schemaguard:ignore because I said so",
        "-- schemaguard:ignore all",
        "-- schemaguard:ignore SG1",
        "-- schemaguard:ignore SG0011",
        "-- schemaguard:ignore SG001, SG1",
        "-- schemaguard:ignore SG001 SG1",
        "-- schemaguard:ignore SG999",
    ],
)
def test_invalid_comments_are_errors_and_suppress_nothing(comment: str) -> None:
    report = lint_source(SourceFile("a.sql", f"SELECT 1;\n  {comment}\nDROP TABLE a;"), Config())
    (error,) = report.errors
    assert error.position == Position(2, 3)
    assert "SG001" in {finding.rule_id for finding in report.findings}
