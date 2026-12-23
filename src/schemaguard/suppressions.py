"""Inline comments that silence a finding.

``-- schemaguard:ignore SG001 -- reason`` applies to

* the whole statement, when it stands on its own line before that statement;
* the next line, when it stands on its own line inside a statement;
* its own line, when it follows code.

A rule ID is required: a blanket "ignore everything" would also hide problems that
are introduced later.
"""

import re
from collections.abc import Collection
from dataclasses import dataclass

from schemaguard.parsing import ParsedSql
from schemaguard.source import SourceFile, Span

_DIRECTIVE = re.compile(r"^(?:--+|/\*+)\s*schemaguard\s*:\s*ignore(?P<rest>.*)", re.S | re.I)
_RULE_IDS = re.compile(r"\s+(?P<ids>SG\d{3}(?:[\s,]+SG\d{3})*)(?!\s*,|\s*SG\d|\w)", re.I)


@dataclass(frozen=True)
class Suppression:
    rule_ids: frozenset[str]
    target: Span

    def covers(self, rule_id: str, span: Span) -> bool:
        overlaps = span.start < self.target.end and self.target.start < span.end
        return overlaps and rule_id in self.rule_ids


@dataclass(frozen=True)
class InvalidSuppression:
    offset: int
    message: str


def find_suppressions(
    source: SourceFile, parsed: ParsedSql, known_ids: Collection[str]
) -> tuple[list[Suppression], list[InvalidSuppression]]:
    valid: list[Suppression] = []
    invalid: list[InvalidSuppression] = []
    for comment in parsed.comments:
        directive = _DIRECTIVE.match(source.text[comment.start : comment.end])
        if not directive:
            continue
        match = _RULE_IDS.match(directive["rest"])
        if not match:
            invalid.append(
                InvalidSuppression(
                    comment.start,
                    "a suppression comment needs valid rule IDs, for example "
                    '"schemaguard:ignore SG001"',
                )
            )
            continue
        rule_ids = frozenset(re.split(r"[\s,]+", match["ids"].upper()))
        if unknown := sorted(rule_ids.difference(known_ids)):
            invalid.append(
                InvalidSuppression(
                    comment.start, f"unknown rule in suppression comment: {', '.join(unknown)}"
                )
            )
        elif target := _target(comment, source, parsed):
            valid.append(Suppression(rule_ids, target))
    return valid, invalid


def _target(comment: Span, source: SourceFile, parsed: ParsedSql) -> Span | None:
    line = source.line_span(comment.start)
    if any(line.start <= token.start < comment.start for token in parsed.code):
        return line
    following = next((token for token in parsed.code if token.start >= comment.end), None)
    if following is None:
        return None
    for statement in parsed.statements:
        if statement.span.start == following.start:
            return statement.span
    return source.line_span(following.start)
