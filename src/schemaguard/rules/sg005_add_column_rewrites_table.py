from collections.abc import Iterator
from typing import Any

from pglast import ast
from pglast.enums import AlterTableType, ConstrType
from pglast.visitors import Visitor

from schemaguard.context import MigrationContext
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, alter_actions, register
from schemaguard.rules.columns import constraints_of, default_expression, is_serial

VOLATILE_FUNCTIONS = frozenset(
    {
        # Built in: marked volatile in PostgreSQL's pg_proc.
        "clock_timestamp",
        "currval",
        "gen_random_uuid",
        "lastval",
        "nextval",
        "random",
        "random_normal",
        "setval",
        "timeofday",
        "uuidv4",
        "uuidv7",
        # From the uuid-ossp and pgcrypto extensions.
        "gen_random_bytes",
        "gen_salt",
        "uuid_generate_v1",
        "uuid_generate_v1mc",
        "uuid_generate_v4",
    }
)


@register
class AddColumnRewritesTable(Rule):
    id = "SG005"
    name = "add-column-rewrites-table"
    summary = "Some new columns force PostgreSQL to rewrite the whole table."
    risk = (
        "A volatile default such as `gen_random_uuid()`, an identity or serial column and a "
        "stored generated column need a different value in every row. PostgreSQL rewrites the "
        "table and all its indexes under an `ACCESS EXCLUSIVE` lock, which blocks reads and "
        "writes until it is done."
    )
    alternative = (
        "Add the column without a default, set the default for new rows with a separate "
        "`ALTER COLUMN ... SET DEFAULT`, and backfill existing rows in small batches."
    )
    help = "add the column without a default, then SET DEFAULT and backfill in batches"
    unsafe_example = "ALTER TABLE users ADD COLUMN token uuid DEFAULT gen_random_uuid();"
    safe_example = """\
SET lock_timeout = '5s';
ALTER TABLE users ADD COLUMN token uuid;
ALTER TABLE users ALTER COLUMN token SET DEFAULT gen_random_uuid();
-- then backfill existing rows in batches"""
    notes = (
        "- PostgreSQL 10 and older rewrite the table for every default that is not `NULL`. From "
        "version 11 constant and stable defaults such as `0` or `now()` are stored in the "
        "catalog and are not reported.\n"
        "- Virtual generated columns (PostgreSQL 18) never need a rewrite and are not reported.\n"
        "- Volatility is looked up in a list of well-known functions. User-defined functions and "
        "domains with constraints can also cause a rewrite, but a migration file does not show "
        "that, so they are not reported."
    )
    references = (
        Reference(
            "PostgreSQL: ALTER TABLE, Notes",
            "https://www.postgresql.org/docs/18/sql-altertable.html#SQL-ALTERTABLE-NOTES",
        ),
        Reference(
            "PostgreSQL 10: ALTER TABLE",
            "https://www.postgresql.org/docs/10/sql-altertable.html",
        ),
        Reference(
            "PostgreSQL: Function Volatility Categories",
            "https://www.postgresql.org/docs/18/xfunc-volatility.html",
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        for table, command, span in alter_actions(statement, context):
            column = command.def_
            if (
                command.subtype == AlterTableType.AT_AddColumn
                and isinstance(column, ast.ColumnDef)
                and (reason := _rewrite_reason(column, context.target_version))
            ):
                yield Violation(
                    span, f'{reason} in column "{column.colname}" rewrites table "{table}"'
                )


def _rewrite_reason(column: ast.ColumnDef, target_version: int) -> str | None:
    if is_serial(column):
        return "a serial type"
    if constraints_of(column, ConstrType.CONSTR_IDENTITY):
        return "an identity"
    generated = constraints_of(column, ConstrType.CONSTR_GENERATED)
    if any(constraint.generated_kind == "s" for constraint in generated):
        return "a stored generated value"
    default = default_expression(column)
    if default is None:
        return None
    if function := _volatile_function(default):
        return f"the volatile default {function}()"
    if target_version < 11:
        return "a default (before PostgreSQL 11)"
    return None


def _volatile_function(expression: ast.Node) -> str | None:
    finder = _VolatileFunctionFinder()
    finder(expression)
    return finder.found


class _VolatileFunctionFinder(Visitor):
    found: str | None = None

    def visit_FuncCall(self, ancestors: Any, node: ast.FuncCall) -> None:  # noqa: N802
        name = str(node.funcname[-1].sval) if node.funcname else ""
        if self.found is None and name in VOLATILE_FUNCTIONS:
            self.found = name
