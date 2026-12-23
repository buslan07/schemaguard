import json
from pathlib import Path
from typing import Any

from jsonschema import Draft4Validator

from schemaguard.linter import FileError, Finding, Report
from schemaguard.reporters.sarif import render_sarif
from schemaguard.rules import Severity, all_rules
from schemaguard.source import Position

SCHEMA = Path(__file__).parent.parent / "data" / "sarif-schema-2.1.0.json"


def validated_run(report: Report) -> dict[str, Any]:
    document = json.loads(render_sarif(report))
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    Draft4Validator.check_schema(schema)
    Draft4Validator(schema, format_checker=Draft4Validator.FORMAT_CHECKER).validate(document)
    (run,) = document["runs"]
    assert isinstance(run, dict)
    return run


def test_results_match_the_official_schema(report: Report) -> None:
    run = validated_run(report)
    result = run["results"][1]
    assert (result["ruleId"], result["level"]) == ("SG001", "error")
    assert result["locations"][0]["physicalLocation"] == {
        "artifactLocation": {"uri": "001%20%C3%A9.sql", "uriBaseId": "%SRCROOT%"},
        "region": {"startLine": 4, "startColumn": 3, "endLine": 4, "endColumn": 16},
    }
    assert run["columnKind"] == "unicodeCodePoints"


def test_rule_indexes_point_at_the_right_rule(report: Report) -> None:
    run = validated_run(report)
    rules = run["tool"]["driver"]["rules"]
    assert [rule["id"] for rule in rules] == list(all_rules())
    for result in run["results"]:
        assert rules[result["ruleIndex"]]["id"] == result["ruleId"]


def test_files_that_cannot_be_checked_become_notifications(report: Report) -> None:
    (invocation,) = validated_run(report)["invocations"]
    assert invocation["executionSuccessful"] is False
    (notification,) = invocation["toolExecutionNotifications"]
    assert "TABEL" in notification["message"]["text"]


def test_clean_report(empty_report: Report) -> None:
    run = validated_run(empty_report)
    assert run["results"] == []
    assert run["invocations"][0]["executionSuccessful"] is True


def test_absolute_paths_info_level_and_missing_position(tmp_path: Path) -> None:
    path = (tmp_path / "a b.sql").as_posix()
    finding = Finding("SG001", Severity.INFO, "x", path, Position(1, 1), Position(1, 2))
    report = Report(files=1, findings=(finding,), errors=(FileError(path, "unreadable"),))
    run = validated_run(report)
    (result,) = run["results"]
    assert result["level"] == "note"
    uri = result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri.startswith("file:///")
    assert uri.endswith("a%20b.sql")
