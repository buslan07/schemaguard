"""Runs the rules over a file."""

from dataclasses import dataclass

from schemaguard.config import Config
from schemaguard.context import MigrationContext
from schemaguard.parsing import SqlSyntaxError, parse
from schemaguard.rules import Severity, all_rules
from schemaguard.source import Position, SourceFile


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
    errors: tuple[FileError, ...] = ()


def lint_source(source: SourceFile, config: Config) -> FileReport:
    try:
        parsed = parse(source.text)
    except SqlSyntaxError as error:
        position = source.position(error.offset)
        return FileReport(errors=(FileError(source.path, error.message, position),))

    rules = [rule() for rule_id, rule in all_rules().items() if rule_id not in config.disable]
    context = MigrationContext(config.target_version, assume_transaction=config.assume_transaction)
    findings = []
    for statement in parsed.statements:
        for rule in rules:
            for violation in rule.check(statement, context):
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
    return FileReport(findings=tuple(findings))
