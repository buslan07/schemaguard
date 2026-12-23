import pytest

from tests.helpers import lines


@pytest.mark.parametrize(
    "sql",
    [
        "ALTER TABLE users RENAME TO people",
        "ALTER TABLE IF EXISTS app.users RENAME TO people",
        "ALTER TABLE users RENAME COLUMN name TO full_name",
        "ALTER TABLE users RENAME name TO full_name",
    ],
)
def test_reports(sql: str) -> None:
    assert lines("SG010", sql) == [1]


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE users (id int); ALTER TABLE users RENAME TO people",
        "CREATE TABLE users (id int); ALTER TABLE users RENAME id TO uid",
        "ALTER TABLE users RENAME CONSTRAINT a TO b",
        "ALTER INDEX a RENAME TO b",
        "ALTER VIEW a RENAME TO b",
        "ALTER TYPE address RENAME ATTRIBUTE a TO b",
    ],
)
def test_ignores(sql: str) -> None:
    assert lines("SG010", sql) == []
