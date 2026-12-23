import pytest

from schemaguard.rules import Severity
from tests.helpers import lines, lint


@pytest.mark.parametrize(
    "sql",
    [
        "ALTER TABLE users ADD COLUMN bio text",
        "ALTER TABLE users VALIDATE CONSTRAINT c, ADD COLUMN bio text",
        "ALTER TABLE users RENAME TO people",
        "ALTER TABLE users RENAME COLUMN a TO b",
        "ALTER TABLE users RENAME CONSTRAINT a TO b",
        "CREATE INDEX i ON users (email)",
        "CREATE TRIGGER t BEFORE INSERT ON users FOR EACH ROW EXECUTE FUNCTION f()",
        "TRUNCATE users",
        "DROP TABLE users",
        "DROP INDEX i",
        "DROP VIEW v",
        "DROP MATERIALIZED VIEW v",
    ],
)
def test_reports(sql: str) -> None:
    assert lines("SG012", sql) == [1]
    assert lines("SG012", f"SET lock_timeout = '5s';\n{sql}") == []


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE users (id int); ALTER TABLE users ADD COLUMN bio text",
        "CREATE TABLE users (id int); DROP TABLE users",
        "CREATE INDEX CONCURRENTLY i ON users (email)",
        "DROP INDEX CONCURRENTLY i",
        "ALTER TABLE users VALIDATE CONSTRAINT c",
        "ALTER TABLE users ALTER COLUMN a SET STATISTICS 100",
        "ALTER TABLE m DETACH PARTITION p CONCURRENTLY",
        "INSERT INTO users VALUES (1)",
        "ALTER TYPE t RENAME ATTRIBUTE a TO b",
        "DROP FUNCTION f()",
    ],
)
def test_ignores(sql: str) -> None:
    assert lines("SG012", sql) == []


def test_reported_once_per_file() -> None:
    sql = "SELECT 1;\nALTER TABLE a ADD b int;\nALTER TABLE a ADD c int;"
    assert lines("SG012", sql) == [2]


def test_timeout_must_come_first() -> None:
    assert lines("SG012", "ALTER TABLE a ADD b int; SET lock_timeout = '5s'") == [1]


def test_is_a_warning_by_default() -> None:
    (finding,) = lint("ALTER TABLE users ADD COLUMN bio text")
    assert finding.severity is Severity.WARNING
