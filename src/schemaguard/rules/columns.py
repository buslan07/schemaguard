"""Helpers for rules that look at column definitions."""

from typing import Any

from pglast import ast
from pglast.enums import ConstrType

_SERIAL_TYPES = frozenset(
    {"smallserial", "serial", "bigserial", "serial2", "serial4", "serial8"},
)


def constraints_of(column: ast.ColumnDef, *types: ConstrType) -> list[ast.Constraint]:
    return [c for c in column.constraints or () if c.contype in types]


def enforced_constraints(column: ast.ColumnDef) -> list[ConstrType]:
    """Types of the column's constraints, without those marked NOT ENFORCED."""
    result: list[ConstrType] = []
    for constraint in column.constraints or ():
        # The grammar yields the attribute as a separate node after its constraint.
        if constraint.contype == ConstrType.CONSTR_ATTR_NOT_ENFORCED:
            result.pop()
        elif constraint.contype is not None:
            result.append(constraint.contype)
    return result


def default_expression(column: ast.ColumnDef) -> Any:
    """The DEFAULT expression, or None if it is missing or a literal NULL."""
    for constraint in constraints_of(column, ConstrType.CONSTR_DEFAULT):
        expression = constraint.raw_expr
        # NULL may be written with a cast, as in NULL::text.
        inner = expression
        while isinstance(inner, ast.TypeCast):
            inner = inner.arg
        if isinstance(inner, ast.A_Const) and inner.isnull:
            return None
        return expression
    return None


def is_serial(column: ast.ColumnDef) -> bool:
    """Whether the type is a shorthand for a column filled from a sequence."""
    names = (column.typeName.names or ()) if column.typeName else ()
    return any(str(name.sval) in _SERIAL_TYPES for name in names)
