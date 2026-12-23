"""The rule interface and the registry."""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, TypeVar

from pglast import ast
from pglast.enums import ObjectType

from schemaguard.context import MigrationContext, TableName
from schemaguard.parsing import Statement
from schemaguard.source import Span


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"

    @property
    def rank(self) -> int:
        return list(Severity).index(self)


@dataclass(frozen=True, slots=True)
class Violation:
    """A problem reported by a rule, before configuration is applied."""

    span: Span
    message: str


@dataclass(frozen=True, slots=True)
class Reference:
    title: str
    url: str


class Rule(ABC):
    """A single check.

    The class attributes are the only source of the rule's documentation: the
    ``explain`` command, the SARIF output and ``docs/rules`` are built from them.
    A new instance is created for every file, so a rule may keep state.
    """

    id: ClassVar[str]
    name: ClassVar[str]
    severity: ClassVar[Severity] = Severity.ERROR
    summary: ClassVar[str]
    """One sentence, shown in lists."""
    risk: ClassVar[str]
    """What goes wrong in production. Markdown."""
    alternative: ClassVar[str]
    """What to do instead. Markdown."""
    help: ClassVar[str]
    """The alternative in one line, shown next to every finding."""
    unsafe_example: ClassVar[str]
    safe_example: ClassVar[str]
    notes: ClassVar[str] = ""
    """Version differences and known blind spots. Markdown."""
    references: ClassVar[tuple[Reference, ...]]

    @abstractmethod
    def check(self, statement: Statement, context: MigrationContext) -> Iterator[Violation]:
        """Yield violations. ``context`` is the state before the statement runs."""


RuleT = TypeVar("RuleT", bound=Rule)

_registry: dict[str, type[Rule]] = {}


def register(rule: type[RuleT]) -> type[RuleT]:
    """Class decorator that makes a rule available to the linter."""
    if rule.id in _registry:
        raise ValueError(f"duplicate rule ID {rule.id}")
    _registry[rule.id] = rule
    return rule


def registered_rules() -> dict[str, type[Rule]]:
    return dict(sorted(_registry.items()))


def alter_actions(
    statement: Statement, context: MigrationContext
) -> Iterator[tuple[TableName, ast.AlterTableCmd, Span]]:
    """Actions of an ``ALTER TABLE`` on a table that existed before this file."""
    node = statement.node
    if not isinstance(node, ast.AlterTableStmt) or node.objtype != ObjectType.OBJECT_TABLE:
        return
    if node.relation is None:
        return
    table = TableName.of(node.relation)
    if context.is_new_table(table):
        return
    for command, span in zip(node.cmds or (), statement.action_spans, strict=True):
        yield table, command, span
