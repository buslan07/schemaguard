"""What is known about the database at a given point of a migration file.

Rules ask the context questions such as "was this table created here?" before the
statement they look at is applied. This is what keeps harmless statements, like an
index on a brand-new table, out of the report.
"""

from dataclasses import dataclass, field, replace
from typing import Any

from pglast import ast
from pglast.enums import (
    AlterTableType,
    BoolExprType,
    ConstrType,
    NullTestType,
    ObjectType,
    TransactionStmtKind,
    VariableSetKind,
)

DEFAULT_SCHEMA = "public"

Constraints = dict[str, frozenset[str]]
"""Constraint name to the columns it proves to be free of NULLs."""


@dataclass(frozen=True, slots=True)
class TableName:
    schema: str
    name: str

    @classmethod
    def of(cls, relation: ast.RangeVar) -> "TableName":
        return cls(relation.schemaname or DEFAULT_SCHEMA, relation.relname or "")

    @classmethod
    def of_parts(cls, parts: tuple[Any, ...]) -> "TableName":
        """Build a name from the list of strings used by ``DROP``."""
        names = [str(part.sval) for part in parts]
        return cls(names[-2] if len(names) > 1 else DEFAULT_SCHEMA, names[-1])

    def __str__(self) -> str:
        return self.name if self.schema == DEFAULT_SCHEMA else f"{self.schema}.{self.name}"


@dataclass(frozen=True)
class _State:
    """Everything a ROLLBACK undoes. Replaced, never mutated."""

    new_tables: frozenset[TableName] = frozenset()
    valid: dict[TableName, Constraints] = field(default_factory=dict)
    not_valid: dict[TableName, Constraints] = field(default_factory=dict)
    session_lock_timeout: bool = False


class MigrationContext:
    def __init__(self, target_version: int, *, assume_transaction: bool = False) -> None:
        self.target_version = target_version
        self.in_transaction = assume_transaction
        self._state = _State()
        self._before_transaction = self._state
        self._local_lock_timeout: bool | None = None

    @property
    def lock_timeout_set(self) -> bool:
        if self._local_lock_timeout is not None:
            return self._local_lock_timeout
        return self._state.session_lock_timeout

    def is_new_table(self, table: TableName) -> bool:
        """Whether the table was created earlier in the same file."""
        return table in self._state.new_tables

    def proves_not_null(self, table: TableName, column: str, *, dropping: frozenset[str]) -> bool:
        """Whether a validated constraint shows that the column has no NULLs.

        ``dropping`` names constraints removed by the statement being checked:
        PostgreSQL does not rely on those.
        """
        constraints = self._state.valid.get(table, {})
        return any(
            column in columns for name, columns in constraints.items() if name not in dropping
        )

    def apply(self, node: ast.Node) -> None:
        """Record the effect of a statement that has already been checked."""
        match node:
            case ast.TransactionStmt():
                self._apply_transaction(node)
            case ast.VariableSetStmt():
                self._apply_set(node)
            case ast.SelectStmt():
                self._apply_select(node)
            case ast.CreateStmt(relation=ast.RangeVar() as relation):
                self._add_table(TableName.of(relation))
            case ast.CreateTableAsStmt(into=ast.IntoClause(rel=ast.RangeVar() as relation)):
                self._add_table(TableName.of(relation))
            case ast.RenameStmt(relation=ast.RangeVar() as relation):
                self._apply_rename(node, TableName.of(relation))
            case ast.DropStmt(removeType=ObjectType.OBJECT_TABLE):
                for parts in node.objects or ():
                    self._forget_table(TableName.of_parts(parts))
            case ast.AlterTableStmt(relation=ast.RangeVar() as relation):
                for command in node.cmds or ():
                    self._apply_alter(TableName.of(relation), command)

    def _apply_transaction(self, node: ast.TransactionStmt) -> None:
        match node.kind:
            case TransactionStmtKind.TRANS_STMT_BEGIN | TransactionStmtKind.TRANS_STMT_START:
                if not self.in_transaction:
                    self._before_transaction = self._state
                self.in_transaction = True
            case TransactionStmtKind.TRANS_STMT_COMMIT | TransactionStmtKind.TRANS_STMT_PREPARE:
                self._end_transaction(chain=bool(node.chain))
            case TransactionStmtKind.TRANS_STMT_ROLLBACK:
                if self.in_transaction:
                    self._state = self._before_transaction
                self._end_transaction(chain=bool(node.chain))

    def _end_transaction(self, *, chain: bool) -> None:
        self._local_lock_timeout = None
        self.in_transaction = chain
        self._before_transaction = self._state

    def _apply_set(self, node: ast.VariableSetStmt) -> None:
        if node.kind == VariableSetKind.VAR_RESET_ALL:
            self._set_lock_timeout(False, local=False)
        elif node.name == "lock_timeout":
            args = node.args or ()
            enabled = node.kind == VariableSetKind.VAR_SET_VALUE and _is_nonzero(args[0])
            self._set_lock_timeout(enabled, local=bool(node.is_local))

    def _apply_select(self, node: ast.SelectStmt) -> None:
        if node.intoClause and node.intoClause.rel:
            self._add_table(TableName.of(node.intoClause.rel))
        for target in node.targetList or ():
            match target.val:
                case ast.FuncCall(
                    funcname=(*_, ast.String(sval="set_config")),
                    args=(
                        ast.A_Const(val=ast.String(sval="lock_timeout")),
                        value,
                        ast.A_Const(val=ast.Boolean(boolval=local)),
                    ),
                ):
                    self._set_lock_timeout(_is_nonzero(value), local=bool(local))

    def _set_lock_timeout(self, enabled: bool, *, local: bool) -> None:
        if not local:
            self._local_lock_timeout = None
            self._state = replace(self._state, session_lock_timeout=enabled)
        elif self.in_transaction:  # SET LOCAL has no effect outside a transaction.
            self._local_lock_timeout = enabled

    def _add_table(self, table: TableName) -> None:
        self._state = replace(self._state, new_tables=self._state.new_tables | {table})

    def _forget_table(self, table: TableName) -> None:
        state = self._state
        self._state = replace(
            state,
            new_tables=state.new_tables - {table},
            valid={key: value for key, value in state.valid.items() if key != table},
            not_valid={key: value for key, value in state.not_valid.items() if key != table},
        )

    def _apply_rename(self, node: ast.RenameStmt, table: TableName) -> None:
        # Constraint knowledge is dropped too: it refers to the old names.
        is_new = self.is_new_table(table)
        self._forget_table(table)
        if is_new:
            renamed = node.renameType == ObjectType.OBJECT_TABLE
            self._add_table(TableName(table.schema, node.newname or "") if renamed else table)

    def _apply_alter(self, table: TableName, command: ast.AlterTableCmd) -> None:
        valid = dict(self._state.valid.get(table, {}))
        not_valid = dict(self._state.not_valid.get(table, {}))
        match command:
            case ast.AlterTableCmd(
                subtype=AlterTableType.AT_AddConstraint, def_=ast.Constraint() as constraint
            ):
                columns = _not_null_columns(constraint, self.target_version)
                if not columns:
                    return
                if not constraint.skip_validation:
                    valid[constraint.conname or f"<unnamed {len(valid)}>"] = columns
                elif constraint.conname:
                    not_valid[constraint.conname] = columns
            case ast.AlterTableCmd(subtype=AlterTableType.AT_ValidateConstraint, name=str(name)):
                if name in not_valid:
                    valid[name] = not_valid.pop(name)
            case ast.AlterTableCmd(subtype=AlterTableType.AT_DropConstraint, name=str(name)):
                valid.pop(name, None)
                not_valid.pop(name, None)
            case _:
                return
        self._state = replace(
            self._state,
            valid={**self._state.valid, table: valid},
            not_valid={**self._state.not_valid, table: not_valid},
        )


def _is_nonzero(value: Any) -> bool:
    """Whether a lock_timeout value such as ``5000`` or ``'5s'`` enables the timeout."""
    match value:
        case ast.A_Const(val=ast.Integer(ival=int(number))):
            return number > 0
        case ast.A_Const(val=ast.Float(fval=str(text)) | ast.String(sval=str(text))):
            return any(digit in text for digit in "123456789")
    return False


def _not_null_columns(constraint: ast.Constraint, target_version: int) -> frozenset[str]:
    """Columns that the constraint, once validated, proves to have no NULLs."""
    if constraint.contype == ConstrType.CONSTR_NOTNULL:
        return frozenset(str(key.sval) for key in constraint.keys or ())
    # SET NOT NULL makes use of CHECK constraints since PostgreSQL 12.
    if constraint.contype == ConstrType.CONSTR_CHECK and target_version >= 12:
        return frozenset(_non_null_operands(constraint.raw_expr))
    return frozenset()


def _non_null_operands(expression: Any) -> list[str]:
    match expression:
        case ast.NullTest(
            nulltesttype=NullTestType.IS_NOT_NULL,
            arg=ast.ColumnRef(fields=(ast.String(sval=str(column)),)),
        ):
            return [column]
        case ast.BoolExpr(boolop=BoolExprType.AND_EXPR, args=args):
            return [column for arg in args or () for column in _non_null_operands(arg)]
    return []
