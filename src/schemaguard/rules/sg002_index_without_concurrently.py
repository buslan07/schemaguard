from collections.abc import Iterator

from pglast import ast

from schemaguard.context import MigrationContext, TableName
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, register


@register
class IndexWithoutConcurrently(Rule):
    id = "SG002"
    name = "index-without-concurrently"
    summary = "CREATE INDEX without CONCURRENTLY blocks writes while the index is built."
    risk = (
        "A plain `CREATE INDEX` holds a `SHARE` lock on the table for the whole build. Reads "
        "continue, but every `INSERT`, `UPDATE` and `DELETE` waits. On a large table this can "
        "take minutes or hours."
    )
    alternative = (
        "Use `CREATE INDEX CONCURRENTLY` outside a transaction block. It scans the table twice "
        "and takes longer, but writes continue. If it fails it leaves an `INVALID` index that "
        "has to be dropped before a retry."
    )
    help = "use CREATE INDEX CONCURRENTLY, outside a transaction"
    unsafe_example = "CREATE INDEX orders_user_id_idx ON orders (user_id);"
    safe_example = "CREATE INDEX CONCURRENTLY orders_user_id_idx ON orders (user_id);"
    notes = (
        "Indexes on tables created earlier in the same file are ignored. `CREATE INDEX ... ON "
        "ONLY` is ignored as well: it is the first step of the documented procedure for "
        "partitioned tables, which do not support `CONCURRENTLY` on the parent."
    )
    references = (
        Reference(
            "PostgreSQL: Building Indexes Concurrently",
            "https://www.postgresql.org/docs/18/sql-createindex.html#SQL-CREATEINDEX-CONCURRENTLY",
        ),
        Reference(
            "PostgreSQL: Table-Level Locks",
            "https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-TABLES",
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        match statement.node:
            case ast.IndexStmt(concurrent=False, relation=ast.RangeVar(inh=True) as relation):
                table = TableName.of(relation)
                if not context.is_new_table(table):
                    yield Violation(
                        statement.span, f'building this index blocks writes to table "{table}"'
                    )
