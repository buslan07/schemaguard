"""Output for scripts."""

import json
from typing import Any

from schemaguard import __version__
from schemaguard.linter import FileError, Finding, Report
from schemaguard.rules import Severity, all_rules

FORMAT_VERSION = 1
"""Increased when a field is removed or changes its meaning."""


def render_json(report: Report) -> str:
    document = {
        "format_version": FORMAT_VERSION,
        "tool": {"name": "schemaguard", "version": __version__},
        "summary": {
            "files": report.files,
            "findings": {severity.value: report.count(severity) for severity in Severity},
            "suppressed": report.suppressed,
            "errors": len(report.errors),
        },
        "findings": [_finding(finding) for finding in report.findings],
        "errors": [_error(error) for error in report.errors],
    }
    # ASCII output survives any console or pipe encoding on Windows.
    return json.dumps(document, indent=2) + "\n"


def _finding(finding: Finding) -> dict[str, Any]:
    rule = all_rules()[finding.rule_id]
    return {
        "rule": finding.rule_id,
        "name": rule.name,
        "severity": finding.severity.value,
        "message": finding.message,
        "help": rule.help,
        "path": finding.path,
        "line": finding.start.line,
        "column": finding.start.column,
        "end_line": finding.end.line,
        "end_column": finding.end.column,
    }


def _error(error: FileError) -> dict[str, Any]:
    return {
        "path": error.path,
        "message": error.message,
        "line": error.position.line if error.position else None,
        "column": error.position.column if error.position else None,
    }
