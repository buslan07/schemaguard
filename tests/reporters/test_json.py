import json

from schemaguard import __version__
from schemaguard.linter import Report
from schemaguard.reporters.json import render_json


def test_document(report: Report) -> None:
    output = render_json(report)
    assert output.isascii()
    document = json.loads(output)
    assert document["format_version"] == 1
    assert document["tool"] == {"name": "schemaguard", "version": __version__}
    assert document["summary"] == {
        "files": 3,
        "findings": {"info": 0, "warning": 1, "error": 1},
        "suppressed": 2,
        "errors": 1,
    }
    assert document["findings"][1] == {
        "rule": "SG001",
        "name": "drop-table-or-column",
        "severity": "error",
        "message": 'dropping column "é" of table "t" permanently deletes its data',
        "help": "stop using it in the application first, then drop it in a later migration",
        "path": "001 é.sql",
        "line": 4,
        "column": 3,
        "end_line": 4,
        "end_column": 16,
    }
    assert document["errors"] == [
        {
            "path": "003.sql",
            "message": 'syntax error at or near "TABEL"',
            "line": 2,
            "column": 6,
        }
    ]


def test_clean_report(empty_report: Report) -> None:
    document = json.loads(render_json(empty_report))
    assert document["findings"] == []
    assert document["errors"] == []
