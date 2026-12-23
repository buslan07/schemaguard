from collections.abc import Iterator

from pglast import ast
from pglast.enums import AlterTableType, ConstrType

from schemaguard.context import MigrationContext
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, alter_actions, register
from schemaguard.rules.columns import constraints_of

_KINDS = {
    ConstrType.CONSTR_PRIMARY: "primary key",
    ConstrType.CONSTR_UNIQUE: "UNIQUE constraint",
    ConstrType.CONSTR_EXCLUSION: "EXCLUDE constraint",
}


@register
class ConstraintBuildsIndex(Rule):
    id = "SG009"
    name = "constraint-builds-index"
    summary = "PRIMARY KEY, UNIQUE and EXCLUDE build an index while blocking reads and writes."
    risk = (
        "These constraints need an index. `ALTER TABLE` builds it under an `ACCESS EXCLUSIVE` "
        "lock, so reads and writes wait for the whole build. This is stricter than a plain "
        "`CREATE INDEX`, which allows reads."
    )
    alternative = (
        "Build the index with `CREATE UNIQUE INDEX CONCURRENTLY` in its own migration and attach "
        "it with `ADD CONSTRAINT ... USING INDEX`, which is fast. For a primary key make the "
        "columns `NOT NULL` first (see SG007), otherwise PostgreSQL scans the table for `NULL`."
    )
    help = "build the index with CREATE UNIQUE INDEX CONCURRENTLY, then ADD CONSTRAINT USING INDEX"
    unsafe_example = "ALTER TABLE users ADD CONSTRAINT users_email_key UNIQUE (email);"
    safe_example = """\
SET lock_timeout = '5s';
CREATE UNIQUE INDEX CONCURRENTLY users_email_key ON users (email);
ALTER TABLE users ADD CONSTRAINT users_email_key UNIQUE USING INDEX users_email_key;"""
    notes = (
        "- `EXCLUDE` constraints cannot be attached to an existing index, so they have no online "
        "alternative. Plan them for a maintenance window.\n"
        "- `USING INDEX` is not supported on partitioned tables."
    )
    references = (
        Reference(
            "PostgreSQL: ALTER TABLE", "https://www.postgresql.org/docs/18/sql-altertable.html"
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        for table, command, span in alter_actions(statement, context):
            for kind in _index_kinds(command):
                yield Violation(
                    span,
                    f'adding a {kind} builds an index and blocks reads and writes on "{table}"',
                )


def _index_kinds(command: ast.AlterTableCmd) -> Iterator[str]:
    match command:
        case ast.AlterTableCmd(
            subtype=AlterTableType.AT_AddConstraint,
            def_=ast.Constraint(contype=kind, indexname=None),
        ) if kind in _KINDS:
            yield _KINDS[kind]
        case ast.AlterTableCmd(subtype=AlterTableType.AT_AddColumn, def_=ast.ColumnDef() as column):
            for kind, label in _KINDS.items():
                if constraints_of(column, kind):
                    yield label
