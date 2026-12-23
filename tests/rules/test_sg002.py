import pytest

from tests.helpers import lines


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE INDEX i ON users (email)",
        "CREATE UNIQUE INDEX IF NOT EXISTS i ON app.users (lower(email)) WHERE id > 1",
        "CREATE TABLE a (id int); CREATE INDEX i ON b (id)",
        "BEGIN; CREATE TABLE a (id int); ROLLBACK; CREATE INDEX i ON a (id)",
    ],
)
def test_reports(sql: str) -> None:
    assert lines("SG002", sql) == [1]


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE INDEX CONCURRENTLY i ON users (email)",
        "CREATE TABLE users (email text); CREATE INDEX i ON users (email)",
        "CREATE TABLE users (email text); CREATE INDEX i ON public.users (email)",
        "CREATE TABLE IF NOT EXISTS users (email text); CREATE INDEX i ON users (email)",
        "CREATE MATERIALIZED VIEW v AS SELECT 1 AS id; CREATE UNIQUE INDEX i ON v (id)",
        "CREATE INDEX i ON ONLY measurements (city_id)",
    ],
)
def test_ignores(sql: str) -> None:
    assert lines("SG002", sql) == []
