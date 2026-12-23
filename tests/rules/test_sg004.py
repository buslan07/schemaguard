import pytest

from tests.helpers import lines


@pytest.mark.parametrize(
    "column",
    [
        "a int NOT NULL",
        "a int NOT NULL DEFAULT NULL",
        "a text DEFAULT NULL::text NOT NULL",
        "a int PRIMARY KEY",
    ],
)
def test_reports(column: str) -> None:
    assert lines("SG004", f"ALTER TABLE users ADD COLUMN {column}") == [1]


@pytest.mark.parametrize(
    "column",
    [
        "a int",
        "a int NULL",
        "a int DEFAULT 0 NOT NULL",
        "a int NOT NULL DEFAULT 0",
        "a bigserial PRIMARY KEY",
        "a int GENERATED ALWAYS AS IDENTITY NOT NULL",
        "a int NOT NULL GENERATED ALWAYS AS (id * 2) STORED",
    ],
)
def test_ignores(column: str) -> None:
    assert lines("SG004", f"ALTER TABLE users ADD COLUMN {column}") == []


def test_ignores_new_tables() -> None:
    sql = "CREATE TABLE users (id int); ALTER TABLE users ADD COLUMN a int NOT NULL"
    assert lines("SG004", sql) == []
