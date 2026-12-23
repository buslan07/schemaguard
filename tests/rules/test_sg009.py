import pytest

from tests.helpers import lines


@pytest.mark.parametrize(
    "action",
    [
        "ADD CONSTRAINT u UNIQUE (email)",
        "ADD PRIMARY KEY (id)",
        "ADD CONSTRAINT e EXCLUDE USING gist (period WITH &&)",
        "ADD COLUMN code text UNIQUE",
        "ADD COLUMN id bigserial PRIMARY KEY",
    ],
)
def test_reports(action: str) -> None:
    assert lines("SG009", f"ALTER TABLE users {action}") == [1]


@pytest.mark.parametrize(
    "action",
    [
        "ADD CONSTRAINT u UNIQUE USING INDEX users_email_idx",
        "ADD CONSTRAINT p PRIMARY KEY USING INDEX users_id_idx",
        "ADD CONSTRAINT c CHECK (id > 0)",
        "ADD COLUMN code text",
        "DROP CONSTRAINT u",
    ],
)
def test_ignores(action: str) -> None:
    assert lines("SG009", f"ALTER TABLE users {action}") == []


def test_ignores_new_tables() -> None:
    sql = "CREATE TABLE users (id int); ALTER TABLE users ADD PRIMARY KEY (id)"
    assert lines("SG009", sql) == []
