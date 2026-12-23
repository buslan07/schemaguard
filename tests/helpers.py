from schemaguard.config import Config
from schemaguard.linter import Finding, lint_source
from schemaguard.source import SourceFile


def lint(sql: str, **settings: object) -> list[Finding]:
    """Lint a migration that must be valid SQL."""
    report = lint_source(SourceFile("migration.sql", sql), Config(**settings))  # type: ignore[arg-type]
    assert report.errors == ()
    return list(report.findings)


def lines(rule_id: str, sql: str, **settings: object) -> list[int]:
    """Lines on which the given rule reports a finding."""
    return [f.start.line for f in lint(sql, **settings) if f.rule_id == rule_id]
