"""A thin layer over pglast that adds the source positions rules need.

pglast exposes PostgreSQL's own grammar, but its tree has no location for the
individual actions of an ``ALTER TABLE``. They are recovered here from the token
stream, so a finding can point at the exact line of a multi-line statement.
"""

from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import dataclass

from pglast import ast
from pglast.parser import ParseError, Token, parse_sql, scan

from schemaguard.source import Span

_COMMENT_TOKENS = frozenset({"SQL_COMMENT", "C_COMMENT"})
_OPENING = frozenset({"ASCII_40", "ASCII_91"})  # ( [
_CLOSING = frozenset({"ASCII_41", "ASCII_93"})  # ) ]
_STAR = "ASCII_42"
_COMMA = "ASCII_44"
_DOT = "ASCII_46"
_SEMICOLON = "ASCII_59"


class SqlSyntaxError(Exception):
    """PostgreSQL's grammar rejects the file."""

    def __init__(self, message: str, offset: int) -> None:
        super().__init__(message)
        self.message = message
        self.offset = offset


@dataclass(frozen=True)
class Statement:
    """One top-level SQL statement.

    ``action_spans`` has one entry per ``ALTER TABLE`` action and is empty for
    every other kind of statement.
    """

    node: ast.Node
    span: Span
    action_spans: tuple[Span, ...] = ()


@dataclass(frozen=True)
class ParsedSql:
    statements: tuple[Statement, ...]
    comments: tuple[Span, ...]
    code: tuple[Span, ...]
    """Spans of all tokens that are not comments."""


def parse(text: str) -> ParsedSql:
    try:
        raw_statements = parse_sql(text)
        tokens = scan(text)
    except ParseError as error:
        message = str(error.args[0])
        offset = error.args[1] if len(error.args) > 1 else None
        raise SqlSyntaxError(message, min(offset or 0, len(text))) from error

    code = [token for token in tokens if token.name not in _COMMENT_TOKENS]
    starts = [token.start for token in code]
    statements = []
    for raw in raw_statements:
        start = raw.stmt_location or 0
        end = start + raw.stmt_len if raw.stmt_len else len(text)
        first, last = bisect_left(starts, start), bisect_left(starts, end)
        own = [token for token in code[first:last] if token.name != _SEMICOLON]
        if raw.stmt is None or not own:
            continue
        actions: tuple[Span, ...] = ()
        if isinstance(raw.stmt, ast.AlterTableStmt):
            actions = tuple(_alter_action_spans(raw.stmt, own))
        statements.append(Statement(raw.stmt, _span(own), actions))
    return ParsedSql(
        statements=tuple(statements),
        comments=tuple(_span([t]) for t in tokens if t.name in _COMMENT_TOKENS),
        code=tuple(_span([t]) for t in code),
    )


def _span(tokens: list[Token]) -> Span:
    # The scanner reports the index of the last character, not one past it.
    return Span(tokens[0].start, tokens[-1].end + 1)


def _alter_action_spans(node: ast.AlterTableStmt, tokens: list[Token]) -> Iterator[Span]:
    groups = _split_on_commas(_tokens_after_table_name(node, tokens))
    if len(groups) == len(node.cmds or ()):
        yield from (_span(group) for group in groups)
    else:  # Unknown syntax: a less precise position is better than a wrong one.
        yield from (_span(tokens) for _ in node.cmds or ())


def _tokens_after_table_name(node: ast.AlterTableStmt, tokens: list[Token]) -> list[Token]:
    location = node.relation.location if node.relation else None
    index = next((i for i, token in enumerate(tokens) if token.start == location), 0) + 1
    while index + 1 < len(tokens) and tokens[index].name == _DOT:
        index += 2
    while index < len(tokens) and tokens[index].name in {_STAR, "ASCII_41"}:
        index += 1
    return tokens[index:]


def _split_on_commas(tokens: list[Token]) -> list[list[Token]]:
    groups: list[list[Token]] = [[]]
    depth = 0
    for token in tokens:
        if token.name in _OPENING:
            depth += 1
        elif token.name in _CLOSING:
            depth -= 1
        if token.name == _COMMA and depth == 0:
            groups.append([])
        else:
            groups[-1].append(token)
    return [group for group in groups if group]
