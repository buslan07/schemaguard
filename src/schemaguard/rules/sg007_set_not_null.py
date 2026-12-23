from collections.abc import Iterator

from pglast import ast
from pglast.enums import AlterTableType, ConstrType

from schemaguard.context import MigrationContext
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, alter_actions, register


@register
class SetNotNull(Rule):
    id = "SG007"
    name = "set-not-null"
    summary = "SET NOT NULL scans the whole table while blocking reads and writes."
    risk = (
        "PostgreSQL checks every row for `NULL` while it holds an `ACCESS EXCLUSIVE` lock. On a "
        "large table all queries wait until the scan ends. If a `NULL` is found, the migration "
        "fails."
    )
    alternative = (
        "Add `CHECK (column IS NOT NULL) NOT VALID`, which takes only a short lock, and run "
        "`VALIDATE CONSTRAINT`, which allows reads and writes. From PostgreSQL 12 `SET NOT NULL` "
        "uses the validated constraint and skips the scan. The helper constraint can then be "
        "dropped. On PostgreSQL 18 `ADD CONSTRAINT ... NOT NULL column NOT VALID` followed by "
        "`VALIDATE CONSTRAINT` does the same without a helper."
    )
    help = "first add and validate a CHECK (... IS NOT NULL) NOT VALID constraint"
    unsafe_example = "ALTER TABLE users ALTER COLUMN email SET NOT NULL;"
    safe_example = """\
SET lock_timeout = '5s';
ALTER TABLE users ADD CONSTRAINT email_present CHECK (email IS NOT NULL) NOT VALID;
ALTER TABLE users VALIDATE CONSTRAINT email_present;
ALTER TABLE users ALTER COLUMN email SET NOT NULL;
ALTER TABLE users DROP CONSTRAINT email_present;"""
    notes = (
        "- The finding disappears when the constraint is added and validated earlier in the same "
        "file and the target version is 12 or newer. Before version 12 PostgreSQL always scans, "
        "so keeping the validated `CHECK` constraint instead of `SET NOT NULL` is the safe "
        "choice.\n"
        "- Run the steps as separate transactions: locks are held until commit.\n"
        "- A constraint validated in a different file is not visible. Suppress the finding in "
        "that case."
    )
    references = (
        Reference(
            "PostgreSQL: ALTER TABLE", "https://www.postgresql.org/docs/18/sql-altertable.html"
        ),
        Reference(
            "PostgreSQL 11: ALTER TABLE", "https://www.postgresql.org/docs/11/sql-altertable.html"
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        actions = list(alter_actions(statement, context))
        dropping = frozenset(
            str(command.name)
            for _, command, _ in actions
            if command.subtype == AlterTableType.AT_DropConstraint
        )
        for table, command, span in actions:
            for column in _columns_made_not_null(command):
                if not context.proves_not_null(table, column, dropping=dropping):
                    yield Violation(
                        span,
                        f'making column "{column}" NOT NULL scans table "{table}" '
                        "while blocking reads and writes",
                    )


def _columns_made_not_null(command: ast.AlterTableCmd) -> list[str]:
    match command:
        case ast.AlterTableCmd(subtype=AlterTableType.AT_SetNotNull, name=str(name)):
            return [name]
        case ast.AlterTableCmd(
            subtype=AlterTableType.AT_AddConstraint,
            def_=ast.Constraint(
                contype=ConstrType.CONSTR_NOTNULL, skip_validation=False, keys=keys
            ),
        ):
            return [str(key.sval) for key in keys or ()]
    return []
