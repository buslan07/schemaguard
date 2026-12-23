"""Runs the rules over a file."""

from dataclasses import dataclass

from schemaguard.config import Config
from schemaguard.context import MigrationContext
from schemaguard.parsing import SqlSyntaxError, parse
from schemaguard.rules import Severity, all_rules
from schemaguard.source import Position, SourceFile
from schemaguard.suppressions import find_suppressions


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: Severity
    message: str
    path: str
    start: Position
    end: Position
    """Position just after the last character."""


@dataclass(frozen=True)
class FileError:
    """A reason why a file could not be checked, or not completely."""

    path: str
    message: str
    position: Position | None = None


@dataclass(frozen=True)
class FileReport:
    findings: tuple[Finding, ...] = ()
    suppressed: int = 0
    errors: tuple[FileError, ...] = ()


def lint_source(source: SourceFile, config: Config) -> FileReport:
    try:
        parsed = parse(source.text)
    except SqlSyntaxError as error:
        position = source.position(error.offset)
        return FileReport(errors=(FileError(source.path, error.message, position),))

    known_rules = all_rules()
    rules = [rule() for rule_id, rule in known_rules.items() if rule_id not in config.disable]
    suppressions, invalid = find_suppressions(source, parsed, known_rules)
    context = MigrationContext(config.target_version, assume_transaction=config.assume_transaction)
    findings = []
    suppressed = 0
    for statement in parsed.statements:
        for rule in rules:
            for violation in rule.check(statement, context):
                if any(item.covers(rule.id, violation.span) for item in suppressions):
                    suppressed += 1
                    continue
                findings.append(
                    Finding(
                        rule_id=rule.id,
                        severity=config.severity.get(rule.id, rule.severity),
                        message=violation.message,
                        path=source.path,
                        start=source.position(violation.span.start),
                        end=source.position(violation.span.end),
                    )
                )
        context.apply(statement.node)
    findings.sort(key=lambda finding: (finding.start.line, finding.start.column, finding.rule_id))
    errors = [
        FileError(source.path, item.message, source.position(item.offset)) for item in invalid
    ]
    return FileReport(tuple(findings), suppressed, tuple(errors))
