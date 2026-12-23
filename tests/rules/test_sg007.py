import pytest

from tests.helpers import lines

SET = "ALTER TABLE users ALTER COLUMN email SET NOT NULL"
ADD = "ALTER TABLE users ADD CONSTRAINT c CHECK (email IS NOT NULL) NOT VALID"
VALIDATE = "ALTER TABLE users VALIDATE CONSTRAINT c"


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        (SET, [1]),
        (f"{ADD};\n{SET}", [2]),
        (f"{ADD};\n{VALIDATE};\nALTER TABLE users ALTER COLUMN name SET NOT NULL", [3]),
        (f"{ADD};\n{VALIDATE};\nALTER TABLE users DROP CONSTRAINT c;\n{SET}", [4]),
        (f"{ADD};\n{VALIDATE};\n{SET},\nDROP CONSTRAINT c", [3]),
        ("ALTER TABLE users ADD CONSTRAINT n NOT NULL email", [1]),
        (f"ALTER TABLE users ADD CONSTRAINT n NOT NULL email NOT VALID;\n{SET}", [2]),
    ],
)
def test_reports(sql: str, expected: list[int]) -> None:
    assert lines("SG007", sql, target_version=18) == expected


@pytest.mark.parametrize(
    "sql",
    [
        f"{ADD}; {VALIDATE}; {SET}",
        f"{ADD}; {VALIDATE}; {SET}; ALTER TABLE users DROP CONSTRAINT c",
        f"CREATE TABLE users (email text); {SET}",
        "ALTER TABLE users ALTER COLUMN email DROP NOT NULL",
        "ALTER TABLE users ADD CONSTRAINT n NOT NULL email NOT VALID",
    ],
)
def test_ignores(sql: str) -> None:
    assert lines("SG007", sql, target_version=18) == []


def test_validated_check_helps_only_since_postgresql_12() -> None:
    sql = f"{ADD};\n{VALIDATE};\n{SET}"
    assert lines("SG007", sql, target_version=11) == [3]
    assert lines("SG007", sql, target_version=12) == []
