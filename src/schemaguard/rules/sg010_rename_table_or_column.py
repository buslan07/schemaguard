from collections.abc import Iterator

from pglast import ast
from pglast.enums import ObjectType

from schemaguard.context import MigrationContext, TableName
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, register


@register
class RenameTableOrColumn(Rule):
    id = "SG010"
    name = "rename-table-or-column"
    summary = "Renaming a table or column breaks the application version that is still running."
    risk = (
        "The rename itself is quick, but the old name stops working at the moment of commit. "
        "During a rolling deployment some instances still use the old name and others already "
        "use the new one, so one group fails whatever the order of steps."
    )
    alternative = (
        "Column: add a new column, write to both, backfill, switch reads, and drop the old one "
        "later. Table: rename it and create a view with the old name in the same transaction, "
        "then remove the view when nothing uses it. Often it is enough to change the name only "
        "in the application's mapping."
    )
    help = "add the new name next to the old one and remove the old one in a later release"
    unsafe_example = "ALTER TABLE users RENAME COLUMN name TO full_name;"
    safe_example = """\
SET lock_timeout = '5s';
ALTER TABLE users ADD COLUMN full_name text;
-- then write to both columns, backfill in batches and switch reads over"""
    notes = (
        "The table rename is reported even if a view with the old name follows. Suppress the "
        "finding after checking that the view covers all uses. Renaming views, indexes and "
        "constraints is not reported."
    )
    references = (
        Reference(
            "PostgreSQL: ALTER TABLE", "https://www.postgresql.org/docs/18/sql-altertable.html"
        ),
        Reference(
            "PostgreSQL: CREATE VIEW, Updatable Views",
            "https://www.postgresql.org/docs/18/sql-createview.html#SQL-CREATEVIEW-UPDATABLE-VIEWS",
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        node = statement.node
        if not isinstance(node, ast.RenameStmt) or node.relation is None:
            return
        table = TableName.of(node.relation)
        if context.is_new_table(table):
            return
        if node.renameType == ObjectType.OBJECT_TABLE:
            what = f'table "{table}"'
        elif (
            node.renameType == ObjectType.OBJECT_COLUMN
            and node.relationType == ObjectType.OBJECT_TABLE
        ):
            what = f'column "{node.subname}" of table "{table}"'
        else:
            return
        yield Violation(
            statement.span,
            f'renaming {what} to "{node.newname}" breaks code that uses the old name',
        )
