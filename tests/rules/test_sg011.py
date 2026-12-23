import pytest

from tests.helpers import lines


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE users SET a = 1",
        "DELETE FROM app.users",
        "UPDATE users SET a = o.a FROM other o",
        "WITH gone AS (DELETE FROM users RETURNING *) INSERT INTO archive SELECT * FROM gone",
        "WITH gone AS (DELETE FROM users RETURNING *) SELECT count(*) FROM gone",
        "UPDATE users SET a = (SELECT 1 WHERE true)",
    ],
)
def test_reports(sql: str) -> None:
    assert lines("SG011", sql) == [1]


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE users SET a = 1 WHERE id = 1",
        "DELETE FROM users WHERE true",
        "CREATE TEMP TABLE t AS SELECT 1 AS a; UPDATE t SET a = 2; DELETE FROM t",
        "INSERT INTO users (id) VALUES (1) ON CONFLICT (id) DO UPDATE SET a = 1",
        "SELECT * FROM users FOR UPDATE",
        "CREATE FUNCTION f() RETURNS void BEGIN ATOMIC DELETE FROM users; END",
        "CREATE RULE r AS ON DELETE TO v DO INSTEAD DELETE FROM users",
    ],
)
def test_ignores(sql: str) -> None:
    assert lines("SG011", sql) == []
