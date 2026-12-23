from collections.abc import Iterator

from pglast import ast
from pglast.enums import AlterTableType

from schemaguard.context import MigrationContext
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, register


@register
class ConcurrentlyInTransaction(Rule):
    id = "SG003"
    name = "concurrently-in-transaction"
    summary = "CONCURRENTLY commands fail inside a transaction block."
    risk = (
        "`CREATE INDEX CONCURRENTLY`, `DROP INDEX CONCURRENTLY`, `REINDEX ... CONCURRENTLY` and "
        "`DETACH PARTITION ... CONCURRENTLY` manage their own transactions. Inside a transaction "
        "block PostgreSQL rejects them with an error, so the migration fails during deployment."
    )
    alternative = (
        "Move the command to its own migration and turn off the transaction that the migration "
        "tool adds around it."
    )
    help = "run it in a separate migration without a transaction"
    unsafe_example = """\
BEGIN;
CREATE INDEX CONCURRENTLY orders_user_id_idx ON orders (user_id);
COMMIT;"""
    safe_example = "CREATE INDEX CONCURRENTLY orders_user_id_idx ON orders (user_id);"
    notes = (
        "Many migration tools run each file in a transaction without any `BEGIN` in the file. "
        "Set `assume-transaction = true` in the configuration if yours does."
    )
    references = (
        Reference(
            "PostgreSQL: CREATE INDEX", "https://www.postgresql.org/docs/18/sql-createindex.html"
        ),
        Reference(
            "PostgreSQL: DROP INDEX", "https://www.postgresql.org/docs/18/sql-dropindex.html"
        ),
        Reference("PostgreSQL: REINDEX", "https://www.postgresql.org/docs/18/sql-reindex.html"),
        Reference(
            "PostgreSQL: ALTER TABLE", "https://www.postgresql.org/docs/18/sql-altertable.html"
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        if context.in_transaction and (command := _concurrent_command(statement.node)):
            yield Violation(statement.span, f"{command} cannot run inside a transaction block")


def _concurrent_command(node: ast.Node) -> str | None:
    match node:
        case ast.IndexStmt(concurrent=True):
            return "CREATE INDEX CONCURRENTLY"
        case ast.DropStmt(concurrent=True):
            return "DROP INDEX CONCURRENTLY"
        case ast.ReindexStmt(params=params) if any(
            option.defname == "concurrently" and _is_on(option) for option in params or ()
        ):
            return "REINDEX CONCURRENTLY"
        case ast.AlterTableStmt(
            cmds=(
                ast.AlterTableCmd(
                    subtype=AlterTableType.AT_DetachPartition,
                    def_=ast.PartitionCmd(concurrent=True),
                ),
            )
        ):
            return "DETACH PARTITION CONCURRENTLY"
    return None


def _is_on(option: ast.DefElem) -> bool:
    """Evaluate a boolean option: a missing value means true."""
    match option.arg:
        case None:
            return True
        case ast.String(sval=str(text)):
            return text.lower() not in {"false", "off"}
        case ast.Integer(ival=number):
            return bool(number)
    return True
