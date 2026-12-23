import pytest

from tests.helpers import lines, lint


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE users",
        "DROP TABLE IF EXISTS app.users CASCADE",
        "ALTER TABLE users DROP COLUMN email",
        "ALTER TABLE users DROP email",
        "CREATE TABLE app.users (id int); DROP TABLE users",
    ],
)
def test_reports(sql: str) -> None:
    assert lines("SG001", sql) == [1]


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE users (id int); DROP TABLE users",
        "CREATE TEMP TABLE users (id int, a int); ALTER TABLE users DROP COLUMN a",
        "DROP VIEW active_users",
        "ALTER TABLE users DROP CONSTRAINT users_email_key",
        "SELECT 'DROP TABLE users'",
        "-- DROP TABLE users",
    ],
)
def test_ignores(sql: str) -> None:
    assert lines("SG001", sql) == []


def test_each_dropped_object_is_reported_on_its_own_line() -> None:
    sql = "ALTER TABLE users\n  DROP COLUMN a,\n  ADD COLUMN b int,\n  DROP COLUMN c;"
    assert lines("SG001", sql) == [2, 4]
    assert lines("SG001", "DROP TABLE a, b") == [1, 1]


def test_message_names_the_object() -> None:
    (finding,) = lint('ALTER TABLE app."Имя" DROP COLUMN "é"', disable={"SG012"})
    assert 'column "é" of table "app.Имя"' in finding.message
