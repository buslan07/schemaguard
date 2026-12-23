from collections.abc import Iterator

from pglast import ast
from pglast.enums import AlterTableType, ObjectType

from schemaguard.context import MigrationContext, TableName
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Severity, Violation, register

# These take SHARE UPDATE EXCLUSIVE, which does not block reads or writes.
_WEAK_ACTIONS = frozenset(
    {
        AlterTableType.AT_ValidateConstraint,
        AlterTableType.AT_SetStatistics,
        AlterTableType.AT_SetOptions,
        AlterTableType.AT_ResetOptions,
        AlterTableType.AT_ClusterOn,
        AlterTableType.AT_DropCluster,
    }
)


@register
class MissingLockTimeout(Rule):
    id = "SG012"
    name = "missing-lock-timeout"
    severity = Severity.WARNING
    summary = "Without lock_timeout a blocked migration can make all queries on a table wait."
    risk = (
        "A schema change has to wait for running transactions that use the table. While it waits, "
        "new queries that conflict with the requested lock queue up behind it, so one long "
        "`SELECT` can turn a fast migration into an outage. By default `lock_timeout` is `0`, "
        "which means waiting forever."
    )
    alternative = (
        "Set `lock_timeout` to a few seconds at the start of the migration, so that it fails "
        "instead of blocking others, and retry it later. Inside a transaction `SET LOCAL` keeps "
        "the setting from leaking into the session."
    )
    help = "start the migration with SET lock_timeout = '5s'"
    unsafe_example = "ALTER TABLE users ADD COLUMN bio text;"
    safe_example = """\
SET lock_timeout = '5s';
ALTER TABLE users ADD COLUMN bio text;"""
    notes = (
        "- Reported once per file, at the first statement that needs a strong lock.\n"
        "- Checked statements: `ALTER TABLE`, `DROP TABLE`/`INDEX`/`VIEW`, `CREATE INDEX`, "
        "`CREATE TRIGGER`, `TRUNCATE` and renames, unless the table was created in the same "
        "file or the command is `CONCURRENTLY`.\n"
        "- `CREATE TABLE` with a foreign key also locks the referenced table. This is not "
        "reported.\n"
        "- Disable the rule if the timeout is set outside the files, for example on the role or "
        "by the migration tool."
    )
    references = (
        Reference(
            "PostgreSQL: lock_timeout",
            "https://www.postgresql.org/docs/18/runtime-config-client.html#GUC-LOCK-TIMEOUT",
        ),
        Reference(
            "PostgreSQL: Table-Level Locks",
            "https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-TABLES",
        ),
    )

    def __init__(self) -> None:
        self._reported = False

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        if self._reported or context.lock_timeout_set:
            return
        if command := _strongly_locking_command(statement.node, context):
            self._reported = True
            yield Violation(
                statement.span, f"{command} may wait for its lock forever: lock_timeout is not set"
            )


def _strongly_locking_command(node: ast.Node, context: MigrationContext) -> str | None:
    def exists(relation: ast.RangeVar) -> bool:
        return not context.is_new_table(TableName.of(relation))

    match node:
        case ast.AlterTableStmt(objtype=ObjectType.OBJECT_TABLE, relation=ast.RangeVar() as rel):
            weak = all(_is_weak(command) for command in node.cmds or ())
            return "ALTER TABLE" if exists(rel) and not weak else None
        case ast.RenameStmt(relation=ast.RangeVar() as rel) if _renames_part_of_table(node):
            return "ALTER TABLE" if exists(rel) else None
        case ast.IndexStmt(concurrent=False, relation=ast.RangeVar() as rel):
            return "CREATE INDEX" if exists(rel) else None
        case ast.CreateTrigStmt(relation=ast.RangeVar() as rel):
            return "CREATE TRIGGER" if exists(rel) else None
        case ast.TruncateStmt():
            return "TRUNCATE" if any(exists(rel) for rel in node.relations or ()) else None
        case ast.DropStmt(removeType=ObjectType.OBJECT_INDEX, concurrent=False):
            return "DROP INDEX"
        case ast.DropStmt(removeType=ObjectType.OBJECT_VIEW):
            return "DROP VIEW"
        case ast.DropStmt(removeType=ObjectType.OBJECT_MATVIEW | ObjectType.OBJECT_TABLE as kind):
            if any(not context.is_new_table(TableName.of_parts(p)) for p in node.objects or ()):
                return "DROP TABLE" if kind == ObjectType.OBJECT_TABLE else "DROP MATERIALIZED VIEW"
    return None


def _renames_part_of_table(node: ast.RenameStmt) -> bool:
    if node.renameType == ObjectType.OBJECT_COLUMN:
        return node.relationType == ObjectType.OBJECT_TABLE
    return node.renameType in {ObjectType.OBJECT_TABLE, ObjectType.OBJECT_TABCONSTRAINT}


def _is_weak(command: ast.AlterTableCmd) -> bool:
    if command.subtype in _WEAK_ACTIONS:
        return True
    return isinstance(command.def_, ast.PartitionCmd) and bool(command.def_.concurrent)
