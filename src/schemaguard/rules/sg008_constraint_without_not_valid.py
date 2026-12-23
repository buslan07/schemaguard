from collections.abc import Iterator

from pglast import ast
from pglast.enums import AlterTableType, ConstrType

from schemaguard.context import MigrationContext
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, alter_actions, register
from schemaguard.rules.columns import default_expression, enforced_constraints

_KINDS = {ConstrType.CONSTR_FOREIGN: "foreign key", ConstrType.CONSTR_CHECK: "CHECK constraint"}


@register
class ConstraintWithoutNotValid(Rule):
    id = "SG008"
    name = "constraint-without-not-valid"
    summary = "A foreign key or CHECK without NOT VALID scans the table while blocking writes."
    risk = (
        "PostgreSQL verifies all existing rows while it holds the lock. For a `CHECK` that is "
        "`ACCESS EXCLUSIVE`, which blocks reads and writes. For a foreign key it is `SHARE ROW "
        "EXCLUSIVE` on both tables, which blocks writes to both."
    )
    alternative = (
        "Add the constraint with `NOT VALID`: new rows are checked at once and existing rows are "
        "not scanned. Then run `VALIDATE CONSTRAINT` in a separate transaction. It takes a `SHARE "
        "UPDATE EXCLUSIVE` lock that allows reads and writes."
    )
    help = "add it with NOT VALID, then run VALIDATE CONSTRAINT in a separate transaction"
    unsafe_example = """\
ALTER TABLE orders
    ADD CONSTRAINT orders_user_fk FOREIGN KEY (user_id) REFERENCES users (id);"""
    safe_example = """\
SET lock_timeout = '5s';
ALTER TABLE orders
    ADD CONSTRAINT orders_user_fk FOREIGN KEY (user_id) REFERENCES users (id) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT orders_user_fk;"""
    notes = (
        "- `ADD COLUMN ... REFERENCES` is reported only together with a default. Without one the "
        "new column is `NULL` in every row and PostgreSQL skips the validation.\n"
        "- `ADD COLUMN ... CHECK` is reported: a column constraint cannot be `NOT VALID`, so add "
        "the constraint separately.\n"
        "- Before PostgreSQL 18 a foreign key on a partitioned table cannot be `NOT "
        "VALID`, so the alternative above does not work there.\n"
        "- `NOT ENFORCED` constraints (PostgreSQL 18) are never checked and are not reported."
    )
    references = (
        Reference(
            "PostgreSQL: ALTER TABLE, Notes",
            "https://www.postgresql.org/docs/18/sql-altertable.html#SQL-ALTERTABLE-NOTES",
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        for table, command, span in alter_actions(statement, context):
            for kind in _validated_kinds(command):
                yield Violation(
                    span, f'adding a {kind} validates all rows of table "{table}" under a lock'
                )


def _validated_kinds(command: ast.AlterTableCmd) -> Iterator[str]:
    match command:
        case ast.AlterTableCmd(
            subtype=AlterTableType.AT_AddConstraint,
            def_=ast.Constraint(contype=kind, skip_validation=False),
        ) if kind in _KINDS:
            yield _KINDS[kind]
        case ast.AlterTableCmd(subtype=AlterTableType.AT_AddColumn, def_=ast.ColumnDef() as column):
            enforced = enforced_constraints(column)
            if ConstrType.CONSTR_CHECK in enforced:
                yield _KINDS[ConstrType.CONSTR_CHECK]
            if ConstrType.CONSTR_FOREIGN in enforced and default_expression(column) is not None:
                yield _KINDS[ConstrType.CONSTR_FOREIGN]
