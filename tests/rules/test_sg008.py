import pytest

from tests.helpers import lines


@pytest.mark.parametrize(
    "action",
    [
        "ADD CONSTRAINT fk FOREIGN KEY (user_id) REFERENCES users (id)",
        "ADD FOREIGN KEY (user_id) REFERENCES users",
        "ADD CONSTRAINT positive CHECK (total > 0)",
        "ADD COLUMN total int CHECK (total > 0)",
        "ADD COLUMN user_id int DEFAULT 1 REFERENCES users (id)",
    ],
)
def test_reports(action: str) -> None:
    assert lines("SG008", f"ALTER TABLE orders {action}") == [1]


@pytest.mark.parametrize(
    "action",
    [
        "ADD CONSTRAINT fk FOREIGN KEY (user_id) REFERENCES users (id) NOT VALID",
        "ADD CONSTRAINT positive CHECK (total > 0) NOT VALID",
        "ADD CONSTRAINT positive CHECK (total > 0) NOT ENFORCED",
        "ADD COLUMN total int CHECK (total > 0) NOT ENFORCED",
        "ADD COLUMN user_id int REFERENCES users (id)",
        "ADD COLUMN user_id int DEFAULT NULL REFERENCES users (id)",
        "ADD CONSTRAINT u UNIQUE (id)",
        "VALIDATE CONSTRAINT fk",
    ],
)
def test_ignores(action: str) -> None:
    assert lines("SG008", f"ALTER TABLE orders {action}") == []


def test_ignores_new_tables() -> None:
    sql = """
        CREATE TABLE orders (user_id int);
        ALTER TABLE orders ADD FOREIGN KEY (user_id) REFERENCES users (id);
    """
    assert lines("SG008", sql) == []


def test_mixed_enforcement_in_one_column_is_reported() -> None:
    sql = "ALTER TABLE t ADD COLUMN a int CHECK (a > 0) CHECK (a < 9) NOT ENFORCED"
    assert lines("SG008", sql) == [1]
