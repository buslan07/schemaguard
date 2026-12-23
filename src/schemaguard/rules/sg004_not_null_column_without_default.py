from collections.abc import Iterator

from pglast import ast
from pglast.enums import AlterTableType, ConstrType

from schemaguard.context import MigrationContext
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, alter_actions, register
from schemaguard.rules.columns import constraints_of, default_expression, is_serial


@register
class NotNullColumnWithoutDefault(Rule):
    id = "SG004"
    name = "not-null-column-without-default"
    summary = "Adding a NOT NULL column without a default fails if the table has rows."
    risk = (
        "Existing rows would get `NULL` in the new column, which violates the constraint, so "
        "PostgreSQL rejects the command unless the table is empty. The migration passes on an "
        "empty development database and fails in production. The same applies to a new "
        "`PRIMARY KEY` column."
    )
    alternative = (
        "Give the column a constant default if one makes sense. Otherwise add it as nullable, "
        "backfill it in batches, and then enforce `NOT NULL` as described in SG007."
    )
    help = "add a constant DEFAULT, or add the column as nullable and backfill it"
    unsafe_example = "ALTER TABLE users ADD COLUMN country text NOT NULL;"
    safe_example = """\
SET lock_timeout = '5s';
ALTER TABLE users ADD COLUMN country text NOT NULL DEFAULT 'unknown';"""
    notes = (
        "Before PostgreSQL 11 a constant default rewrites the table, see SG005. The default of "
        "a domain type is not visible in the migration, so such a column is reported even if "
        "the domain has one."
    )
    references = (
        Reference(
            "PostgreSQL: ALTER TABLE", "https://www.postgresql.org/docs/18/sql-altertable.html"
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        for table, command, span in alter_actions(statement, context):
            column = command.def_
            if (
                command.subtype == AlterTableType.AT_AddColumn
                and isinstance(column, ast.ColumnDef)
                and constraints_of(column, ConstrType.CONSTR_NOTNULL, ConstrType.CONSTR_PRIMARY)
                and not _has_value(column)
            ):
                yield Violation(
                    span,
                    f'adding required column "{column.colname}" without a default fails '
                    f'if table "{table}" has rows',
                )


def _has_value(column: ast.ColumnDef) -> bool:
    filled = constraints_of(column, ConstrType.CONSTR_IDENTITY, ConstrType.CONSTR_GENERATED)
    return bool(filled) or is_serial(column) or default_expression(column) is not None
