import pytest

from tests.helpers import lines


@pytest.mark.parametrize(
    "action",
    [
        "ALTER COLUMN id TYPE bigint",
        "ALTER id SET DATA TYPE text",
        "ALTER COLUMN id TYPE int USING id::int",
    ],
)
def test_reports(action: str) -> None:
    assert lines("SG006", f"ALTER TABLE orders {action}") == [1]


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE orders (id int); ALTER TABLE orders ALTER COLUMN id TYPE bigint",
        "ALTER TABLE orders ALTER COLUMN id SET DEFAULT 1",
        "ALTER TABLE orders ADD COLUMN id bigint",
        "ALTER TYPE address ALTER ATTRIBUTE zip TYPE text",
    ],
)
def test_ignores(sql: str) -> None:
    assert lines("SG006", sql) == []
