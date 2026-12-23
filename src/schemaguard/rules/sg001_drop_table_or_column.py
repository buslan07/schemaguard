from collections.abc import Iterator

from pglast import ast
from pglast.enums import AlterTableType, ObjectType

from schemaguard.context import MigrationContext, TableName
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, alter_actions, register


@register
class DropTableOrColumn(Rule):
    id = "SG001"
    name = "drop-table-or-column"
    summary = "Dropping a table or column loses data and breaks code that still uses it."
    risk = (
        "`DROP TABLE` and `DROP COLUMN` cannot be undone after commit, short of restoring a "
        "backup. During a rolling deployment the previous application version is still running "
        "and starts to fail as soon as the object is gone. Both commands also take an "
        "`ACCESS EXCLUSIVE` lock, which blocks reads and writes."
    )
    alternative = (
        "Remove every use of the object from the application and deploy that first. Drop the "
        "object in a later migration, after checking that nothing reads it and that a backup "
        "exists, and record that decision with a suppression comment."
    )
    help = "stop using it in the application first, then drop it in a later migration"
    unsafe_example = "ALTER TABLE users DROP COLUMN nickname;"
    safe_example = """\
SET lock_timeout = '5s';
-- schemaguard:ignore SG001 -- unused since the previous release, backup verified
ALTER TABLE users DROP COLUMN nickname;"""
    notes = "Tables created earlier in the same file are ignored."
    references = (
        Reference(
            "PostgreSQL: ALTER TABLE", "https://www.postgresql.org/docs/18/sql-altertable.html"
        ),
        Reference(
            "PostgreSQL: DROP TABLE", "https://www.postgresql.org/docs/18/sql-droptable.html"
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        node = statement.node
        if isinstance(node, ast.DropStmt) and node.removeType == ObjectType.OBJECT_TABLE:
            for parts in node.objects or ():
                table = TableName.of_parts(parts)
                if not context.is_new_table(table):
                    yield Violation(
                        statement.span, f'dropping table "{table}" permanently deletes its data'
                    )
        for table, command, span in alter_actions(statement, context):
            if command.subtype == AlterTableType.AT_DropColumn:
                yield Violation(
                    span,
                    f'dropping column "{command.name}" of table "{table}" '
                    "permanently deletes its data",
                )
