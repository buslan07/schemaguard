"""SARIF 2.1.0 output, the format of GitHub code scanning."""

import json
from pathlib import PurePath
from typing import Any
from urllib.parse import quote

from schemaguard import __version__
from schemaguard.linter import FileError, Finding, Report
from schemaguard.rules import Rule, Severity, all_rules

SCHEMA_URI = (
    "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"
)
_LEVELS = {Severity.ERROR: "error", Severity.WARNING: "warning", Severity.INFO: "note"}


def render_sarif(report: Report) -> str:
    rules = all_rules()
    indexes = {rule_id: index for index, rule_id in enumerate(rules)}
    run = {
        "tool": {
            "driver": {
                "name": "SchemaGuard",
                "version": __version__,
                "semanticVersion": __version__,
                "rules": [_rule(rule) for rule in rules.values()],
            }
        },
        "columnKind": "unicodeCodePoints",
        "invocations": [
            {
                "executionSuccessful": not report.errors,
                "toolExecutionNotifications": [_notification(e) for e in report.errors],
            }
        ],
        "results": [_result(finding, indexes) for finding in report.findings],
    }
    document = {"$schema": SCHEMA_URI, "version": "2.1.0", "runs": [run]}
    return json.dumps(document, indent=2) + "\n"


def _rule(rule: type[Rule]) -> dict[str, Any]:
    return {
        "id": rule.id,
        "name": "".join(word.capitalize() for word in rule.name.split("-")),
        "shortDescription": {"text": rule.summary},
        "fullDescription": {"text": rule.risk.replace("`", "")},
        "help": {
            "text": rule.alternative.replace("`", ""),
            "markdown": f"{rule.risk}\n\n**Safer alternative:** {rule.alternative}",
        },
        "helpUri": rule.references[0].url,
        "defaultConfiguration": {"level": _LEVELS[rule.severity]},
        "properties": {"tags": ["postgresql", "migration"]},
    }


def _result(finding: Finding, indexes: dict[str, int]) -> dict[str, Any]:
    help_text = all_rules()[finding.rule_id].help
    return {
        "ruleId": finding.rule_id,
        "ruleIndex": indexes[finding.rule_id],
        "level": _LEVELS[finding.severity],
        "message": {"text": f"{finding.message}. Safer: {help_text}."},
        "locations": [
            _location(
                finding.path,
                {
                    "startLine": finding.start.line,
                    "startColumn": finding.start.column,
                    "endLine": finding.end.line,
                    "endColumn": finding.end.column,
                },
            )
        ],
    }


def _notification(error: FileError) -> dict[str, Any]:
    region = (
        {"startLine": error.position.line, "startColumn": error.position.column}
        if error.position
        else None
    )
    return {
        "level": "error",
        "message": {"text": error.message},
        "locations": [_location(error.path, region)],
    }


def _location(path: str, region: dict[str, int] | None) -> dict[str, Any]:
    pure = PurePath(path)
    artifact = (
        {"uri": pure.as_uri()}
        if pure.is_absolute()
        else {"uri": quote(path), "uriBaseId": "%SRCROOT%"}
    )
    physical: dict[str, Any] = {"artifactLocation": artifact}
    if region:
        physical["region"] = region
    return {"physicalLocation": physical}
