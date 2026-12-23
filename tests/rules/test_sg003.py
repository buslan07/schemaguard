import pytest

from tests.helpers import lines

COMMANDS = [
    "CREATE INDEX CONCURRENTLY i ON users (email)",
    "DROP INDEX CONCURRENTLY i",
    "REINDEX TABLE CONCURRENTLY users",
    "REINDEX (VERBOSE, CONCURRENTLY) INDEX i",
    "ALTER TABLE measurements DETACH PARTITION m2020 CONCURRENTLY",
]


@pytest.mark.parametrize("command", COMMANDS)
def test_reports_only_inside_a_transaction(command: str) -> None:
    assert lines("SG003", f"BEGIN;\n{command};\nCOMMIT;") == [2]
    assert lines("SG003", f"BEGIN;\nCOMMIT;\n{command};") == []


@pytest.mark.parametrize("command", COMMANDS)
def test_assume_transaction_setting(command: str) -> None:
    assert lines("SG003", command, assume_transaction=True) == [1]
    assert lines("SG003", f"COMMIT;\n{command}", assume_transaction=True) == []


@pytest.mark.parametrize(
    "command",
    [
        "CREATE INDEX i ON users (email)",
        "DROP INDEX i",
        "REINDEX TABLE users",
        "REINDEX (CONCURRENTLY false) TABLE users",
        "REINDEX (CONCURRENTLY 0) TABLE users",
        "ALTER TABLE measurements DETACH PARTITION m2020",
    ],
)
def test_ignores_plain_commands(command: str) -> None:
    assert lines("SG003", f"BEGIN; {command}; COMMIT") == []
