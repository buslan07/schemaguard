"""Output for people."""

from schemaguard.linter import Report
from schemaguard.rules import Severity, all_rules


def render_text(report: Report) -> str:
    rules = all_rules()
    lines = []
    for error in report.errors:
        position = f":{error.position.line}:{error.position.column}" if error.position else ""
        lines.append(f"{error.path}{position}: cannot check: {error.message}")
    for finding in report.findings:
        location = f"{finding.path}:{finding.start.line}:{finding.start.column}"
        lines.append(f"{location}: {finding.severity} {finding.rule_id} {finding.message}")
        lines.append(f"    help: {rules[finding.rule_id].help}")
    if lines:
        lines.append("")
    lines.append(_summary(report))
    # Quoted SQL identifiers may contain line breaks or terminal escape sequences.
    return "".join(_printable(line) + "\n" for line in lines)


def _summary(report: Report) -> str:
    counts = [
        _count(report.count(severity), noun)
        for severity, noun in (
            (Severity.ERROR, "error"),
            (Severity.WARNING, "warning"),
            (Severity.INFO, "note"),
        )
        if report.count(severity)
    ]
    summary = f"{', '.join(counts) or 'No problems found'} in {_count(report.files, 'file')}"
    if report.suppressed:
        summary += f", {report.suppressed} suppressed"
    if report.errors:
        summary += f", {_count(len(report.errors), 'problem')} prevented a complete check"
    return summary


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def _printable(line: str) -> str:
    return "".join(c if c.isprintable() else c.encode("unicode_escape").decode() for c in line)
