import pytest

from schemaguard.context import MigrationContext, TableName
from schemaguard.parsing import parse


def after(
    sql: str, *, target_version: int = 18, assume_transaction: bool = False
) -> MigrationContext:
    context = MigrationContext(target_version, assume_transaction=assume_transaction)
    for statement in parse(sql).statements:
        context.apply(statement.node)
    return context


USERS = TableName("public", "users")


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE users (id int)",
        "CREATE TABLE public.users (id int)",
        "CREATE TEMP TABLE users AS SELECT 1",
        "CREATE MATERIALIZED VIEW users AS SELECT 1",
        "SELECT 1 AS id INTO users",
        "CREATE TABLE people (id int); ALTER TABLE people RENAME TO users",
        "CREATE TABLE users (a int); ALTER TABLE users RENAME COLUMN a TO b",
        "BEGIN; CREATE TABLE users (id int); COMMIT",
    ],
)
def test_new_tables_are_recognised(sql: str) -> None:
    assert after(sql).is_new_table(USERS)


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "CREATE TABLE app.users (id int)",
        'CREATE TABLE "Users" (id int)',
        "CREATE TABLE users (id int); DROP TABLE users",
        "CREATE TABLE users (id int); ALTER TABLE users RENAME TO people",
        "BEGIN; CREATE TABLE users (id int); ROLLBACK",
    ],
)
def test_other_tables_are_not_new(sql: str) -> None:
    assert not after(sql).is_new_table(USERS)


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("BEGIN", True),
        ("START TRANSACTION", True),
        ("BEGIN; COMMIT", False),
        ("BEGIN; END", False),
        ("BEGIN; ROLLBACK", False),
        ("BEGIN; COMMIT AND CHAIN", True),
        ("BEGIN; SAVEPOINT s; ROLLBACK TO s", True),
    ],
)
def test_transaction_state(sql: str, expected: bool) -> None:
    assert after(sql).in_transaction is expected


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("", False),
        ("SET lock_timeout = '5s'", True),
        ("SET lock_timeout TO 5000", True),
        ("SET SESSION lock_timeout = '0.5s'", True),
        ("SELECT set_config('lock_timeout', '5s', false)", True),
        ("SELECT pg_catalog.set_config('lock_timeout', '5s', false)", True),
        ("SET lock_timeout = 0", False),
        ("SET lock_timeout = '0ms'", False),
        ("SET statement_timeout = '5s'", False),
        ("SET lock_timeout = '5s'; RESET lock_timeout", False),
        ("SET lock_timeout = '5s'; RESET ALL", False),
        ("SET lock_timeout = '5s'; SET lock_timeout TO DEFAULT", False),
        ("SET LOCAL lock_timeout = '5s'", False),
        ("BEGIN; SET LOCAL lock_timeout = '5s'", True),
        ("BEGIN; SET LOCAL lock_timeout = '5s'; COMMIT", False),
        ("SET lock_timeout = '5s'; BEGIN; SET LOCAL lock_timeout = 0", False),
        ("SET lock_timeout = '5s'; BEGIN; SET LOCAL lock_timeout = 0; COMMIT", True),
        ("BEGIN; SET lock_timeout = '5s'; ROLLBACK", False),
        ("BEGIN; SET lock_timeout = '5s'; COMMIT", True),
    ],
)
def test_lock_timeout_state(sql: str, expected: bool) -> None:
    assert after(sql).lock_timeout_set is expected


def test_assumed_transaction_gives_set_local_an_effect() -> None:
    context = after("SET LOCAL lock_timeout = '5s'", assume_transaction=True)
    assert context.in_transaction
    assert context.lock_timeout_set


ADD_CHECK = "ALTER TABLE users ADD CONSTRAINT c CHECK (email IS NOT NULL)"


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        (ADD_CHECK, True),
        ("ALTER TABLE users ADD CHECK (email IS NOT NULL AND length(email) > 3)", True),
        (f"{ADD_CHECK} NOT VALID; ALTER TABLE users VALIDATE CONSTRAINT c", True),
        (f"{ADD_CHECK} NOT VALID", False),
        (f"{ADD_CHECK}; ALTER TABLE users DROP CONSTRAINT c", False),
        ("ALTER TABLE users ADD CHECK (email IS NOT NULL OR id > 1)", False),
        ("ALTER TABLE users ADD CHECK (name IS NOT NULL)", False),
        ("ALTER TABLE users ADD CHECK (email IS NULL)", False),
        (f"{ADD_CHECK}; ALTER TABLE users RENAME COLUMN email TO mail", False),
        ("ALTER TABLE users ADD CONSTRAINT n NOT NULL email", True),
    ],
)
def test_not_null_proofs(sql: str, expected: bool) -> None:
    assert after(sql).proves_not_null(USERS, "email", dropping=frozenset()) is expected


def test_not_null_proof_ignores_constraints_being_dropped() -> None:
    assert not after(ADD_CHECK).proves_not_null(USERS, "email", dropping=frozenset({"c"}))


def test_check_constraints_prove_nothing_before_postgresql_12() -> None:
    context = after(ADD_CHECK, target_version=11)
    assert not context.proves_not_null(USERS, "email", dropping=frozenset())
