from schemaguard.config import Config
from schemaguard.linter import Report, lint_source
from schemaguard.reporters.text import render_text
from schemaguard.source import SourceFile


def test_findings_errors_and_summary(report: Report) -> None:
    assert render_text(report) == (
        '003.sql:2:6: cannot check: syntax error at or near "TABEL"\n'
        "001 é.sql:3:1: warning SG012 ALTER TABLE may wait for its lock forever: "
        "lock_timeout is not set\n"
        "    help: start the migration with SET lock_timeout = '5s'\n"
        '001 é.sql:4:3: error SG001 dropping column "é" of table "t" '
        "permanently deletes its data\n"
        "    help: stop using it in the application first, then drop it in a later migration\n"
        "\n"
        "1 error, 1 warning in 3 files, 2 suppressed, 1 problem prevented a complete check\n"
    )


def test_clean_report(empty_report: Report) -> None:
    assert render_text(empty_report) == "No problems found in 1 file\n"


def test_control_characters_in_identifiers_are_escaped() -> None:
    sql = 'DROP TABLE "a\n::error::\x1b[31m"'
    findings = lint_source(SourceFile("a.sql", sql), Config()).findings
    output = render_text(Report(files=1, findings=findings))
    assert r"a\n::error::\x1b[31m" in output
    assert "\x1b" not in output
