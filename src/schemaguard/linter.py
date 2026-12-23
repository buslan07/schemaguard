"""Runs the rules over files."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from schemaguard.config import Config
from schemaguard.context import MigrationContext
from schemaguard.discovery import display_path
from schemaguard.parsing import SqlSyntaxError, parse
from schemaguard.rules import Severity, all_rules
from schemaguard.source import Position, SourceError, SourceFile, read_source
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


@dataclass(frozen=True)
class Report:
    """The combined result for all files."""

    files: int = 0
    findings: tuple[Finding, ...] = ()
    suppressed: int = 0
    errors: tuple[FileError, ...] = ()

    def count(self, severity: Severity) -> int:
        return sum(finding.severity is severity for finding in self.findings)


def lint_files(paths: Iterable[Path], config: Config, base: Path) -> Report:
    """Check files. Paths in the report are relative to ``base`` where possible."""
    reports = [_lint_file(path, display_path(path, base), config) for path in paths]
    return Report(
        files=len(reports),
        findings=tuple(finding for report in reports for finding in report.findings),
        suppressed=sum(report.suppressed for report in reports),
        errors=tuple(error for report in reports for error in report.errors),
    )


def _lint_file(path: Path, name: str, config: Config) -> FileReport:
    try:
        source = read_source(path, name)
    except SourceError as error:
        return FileReport(errors=(FileError(name, str(error)),))
    return lint_source(source, config)
