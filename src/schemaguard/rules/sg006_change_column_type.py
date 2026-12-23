from collections.abc import Iterator

from pglast.enums import AlterTableType

from schemaguard.context import MigrationContext
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, alter_actions, register


@register
class ChangeColumnType(Rule):
    id = "SG006"
    name = "change-column-type"
    summary = "Changing a column type usually rewrites the table and its indexes."
    risk = (
        "`ALTER COLUMN ... TYPE` normally rewrites the table and all its indexes under an "
        "`ACCESS EXCLUSIVE` lock, so nobody can read or write the table until it is done. It "
        "needs up to twice the disk space, and code that expects the old type may break."
    )
    alternative = (
        "Add a new column with the new type, keep it in sync with a trigger or from the "
        "application, backfill in batches, switch reads over, and drop the old column later."
    )
    help = "add a new column, backfill it in batches and switch over"
    unsafe_example = "ALTER TABLE orders ALTER COLUMN id TYPE bigint;"
    safe_example = """\
SET lock_timeout = '5s';
ALTER TABLE orders ADD COLUMN id_new bigint;
-- then sync new writes, backfill in batches and switch over"""
    notes = (
        "Some changes need no rewrite, for example `varchar(50)` to `varchar(100)` or `varchar` "
        "to `text`. The old type is not part of the migration, so SchemaGuard cannot recognise "
        "them and reports every type change. Suppress the finding once you have checked the old "
        "type."
    )
    references = (
        Reference(
            "PostgreSQL: ALTER TABLE, Notes",
            "https://www.postgresql.org/docs/18/sql-altertable.html#SQL-ALTERTABLE-NOTES",
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        for table, command, span in alter_actions(statement, context):
            if command.subtype == AlterTableType.AT_AlterColumnType:
                yield Violation(
                    span,
                    f'changing the type of column "{command.name}" may rewrite table "{table}"',
                )
