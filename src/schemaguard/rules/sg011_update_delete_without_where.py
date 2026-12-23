from collections.abc import Iterator
from typing import Any

from pglast import ast
from pglast.visitors import Visitor

from schemaguard.context import MigrationContext, TableName
from schemaguard.parsing import Statement
from schemaguard.rules.base import Reference, Rule, Violation, register


@register
class UpdateDeleteWithoutWhere(Rule):
    id = "SG011"
    name = "update-delete-without-where"
    summary = "UPDATE or DELETE without WHERE changes every row in one transaction."
    risk = (
        "If the `WHERE` was forgotten, the data is lost. If it was not, the statement still locks "
        "every row until commit, so concurrent updates wait, and it leaves a dead version of "
        "each row for `VACUUM` to clean up."
    )
    alternative = (
        "Limit the statement with `WHERE` and process a large table in batches, committing after "
        "each one. If changing every row of a small table is intended, suppress the finding."
    )
    help = "add a WHERE clause and work in batches"
    unsafe_example = "UPDATE users SET active = true;"
    safe_example = """\
UPDATE users SET active = true
WHERE id BETWEEN 1 AND 10000 AND active IS NULL;"""
    notes = (
        "Statements inside `WITH` are checked too. The condition itself is not evaluated: "
        "`WHERE true` counts as a deliberate choice. The bodies of functions and `DO` blocks are "
        "not analysed."
    )
    references = (
        Reference(
            "PostgreSQL: Row-Level Locks",
            "https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-ROWS",
        ),
        Reference(
            "PostgreSQL: Routine Vacuuming",
            "https://www.postgresql.org/docs/18/routine-vacuuming.html",
        ),
    )

    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        # Function definitions also contain statements, but do not run them.
        if not isinstance(
            statement.node, ast.SelectStmt | ast.InsertStmt | ast.UpdateStmt | ast.DeleteStmt
        ):
            return
        finder = _UnboundedStatementFinder()
        finder(statement.node)
        for command, relation in finder.found:
            table = TableName.of(relation)
            if not context.is_new_table(table):
                yield Violation(
                    statement.span, f'{command} without WHERE affects every row of table "{table}"'
                )


class _UnboundedStatementFinder(Visitor):
    def __init__(self) -> None:
        self.found: list[tuple[str, ast.RangeVar]] = []

    def visit_UpdateStmt(self, ancestors: Any, node: ast.UpdateStmt) -> None:  # noqa: N802
        if node.whereClause is None and node.relation is not None:
            self.found.append(("UPDATE", node.relation))

    def visit_DeleteStmt(self, ancestors: Any, node: ast.DeleteStmt) -> None:  # noqa: N802
        if node.whereClause is None and node.relation is not None:
            self.found.append(("DELETE", node.relation))
