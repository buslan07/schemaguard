import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from schemaguard import __version__
from schemaguard.cli import app
from schemaguard.rules import all_rules

UNSAFE = "SET lock_timeout = '5s';\nDROP TABLE users;\n"
WARNING_ONLY = "ALTER TABLE users ADD COLUMN bio text;\n"
SAFE = "CREATE TABLE users (id int);\n"
BROKEN = "DROP TABEL users;\n"


@pytest.fixture(autouse=True)
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty repository as the current directory."""
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    return tmp_path


def write(name: str, text: str) -> str:
    Path(name).write_text(text, encoding="utf-8")
    return name


def run(*args: str) -> Result:
    return CliRunner().invoke(app, list(args))


@pytest.mark.parametrize(
    ("sql", "options", "exit_code"),
    [
        (SAFE, [], 0),
        ("", [], 0),
        (UNSAFE, [], 1),
        (UNSAFE, ["--fail-on", "never"], 0),
        (WARNING_ONLY, [], 0),
        (WARNING_ONLY, ["--fail-on", "warning"], 1),
        (BROKEN, [], 2),
        (BROKEN, ["--fail-on", "never"], 2),
        ("-- schemaguard:ignore\nSELECT 1;", [], 2),
    ],
)
def test_exit_codes(sql: str, options: list[str], exit_code: int) -> None:
    result = run("check", write("a.sql", sql), *options)
    assert result.exit_code == exit_code, result.output


def test_error_in_one_file_does_not_hide_findings_in_another() -> None:
    result = run("check", write("a.sql", BROKEN), write("b.sql", UNSAFE))
    assert result.exit_code == 2
    assert "a.sql:1:6: cannot check" in result.stdout
    assert "b.sql:2:1: error SG001" in result.stdout


def test_file_in_another_encoding_is_an_error_not_a_clean_result(project: Path) -> None:
    (project / "a.sql").write_bytes("DROP TABLE users; -- удалить".encode("cp1251"))
    result = run("check", "a.sql")
    assert result.exit_code == 2
    assert "a.sql: cannot check: not valid UTF-8" in result.stdout


@pytest.mark.parametrize(
    "args",
    [
        ["check"],
        ["check", "missing.sql"],
        ["check", ".", "--format", "xml"],
        ["check", ".", "--target-version", "9"],
        ["check", ".", "--config", "missing.toml"],
        ["check", ".", "--output", "missing/report.json"],
        ["unknown"],
    ],
)
def test_usage_errors(args: list[str]) -> None:
    write("a.sql", SAFE)
    assert run(*args).exit_code == 2


def test_directory_without_sql_files_is_clean() -> None:
    result = run("check", ".")
    assert result.exit_code == 0
    assert "No SQL files to check." in result.stderr


def test_configuration_file_is_applied(project: Path) -> None:
    (project / "old").mkdir()
    write("old/a.sql", UNSAFE)
    write("b.sql", WARNING_ONLY)
    write("schemaguard.toml", 'exclude = ["old/"]\nfail-on = "warning"')
    result = run("check", ".")
    assert result.exit_code == 1
    assert "SG001" not in result.stdout
    assert run("check", ".", "--fail-on", "error").exit_code == 0


def test_target_version_option_overrides_the_file() -> None:
    write("schemaguard.toml", "target-version = 10")
    write("a.sql", "ALTER TABLE t ADD COLUMN a int DEFAULT 0;")
    assert "SG005" in run("check", ".").stdout
    assert "SG005" not in run("check", ".", "--target-version", "11").stdout


def test_json_on_stdout_is_a_single_document() -> None:
    result = run("check", write("a.sql", UNSAFE), "--format", "json")
    assert json.loads(result.stdout)["findings"][0]["rule"] == "SG001"


def test_output_file_leaves_the_text_report_on_screen(project: Path) -> None:
    result = run("check", write("a.sql", UNSAFE), "--format", "sarif", "--output", "out.sarif")
    assert result.exit_code == 1
    assert "error SG001" in result.stdout
    document = json.loads((project / "out.sarif").read_text(encoding="utf-8"))
    assert document["version"] == "2.1.0"


def test_version() -> None:
    assert run("--version").stdout == f"schemaguard {__version__}\n"


def test_help_shows_defaults() -> None:
    output = run("check", "--help").output
    assert "default: (error)" in output
    assert "default: (15)" in output


def test_rules_lists_every_rule() -> None:
    lines = run("rules").stdout.splitlines()
    assert [line.split()[:3] for line in lines] == [
        [rule.id, rule.severity.value, rule.name] for rule in all_rules().values()
    ]


def test_explain_shows_risk_and_alternative() -> None:
    result = run("explain", "sg002")
    assert result.exit_code == 0
    assert result.stdout.startswith("# SG002: index-without-concurrently\n")
    assert "## Why it is dangerous" in result.stdout
    assert "## Safer alternative" in result.stdout


def test_explain_unknown_rule() -> None:
    result = run("explain", "SG999")
    assert result.exit_code == 2
    assert "unknown rule SG999" in result.stderr


def in_subprocess(code: list[str], encoding: str) -> subprocess.CompletedProcess[bytes]:
    env = {**os.environ, "PYTHONIOENCODING": encoding, "PYTHONUTF8": "0"}
    return subprocess.run([sys.executable, *code], capture_output=True, env=env, check=False)


def test_legacy_console_encoding_does_not_crash() -> None:
    write("a.sql", 'DROP TABLE "é😀";')
    result = in_subprocess(["-m", "schemaguard", "check", "a.sql"], "cp1251")
    assert result.returncode == 1
    assert rb"\xe9\U0001f600" in result.stdout


def test_internal_errors_do_not_look_like_findings() -> None:
    code = (
        "import sys, schemaguard.cli as cli\n"
        "def crash(*args): raise RuntimeError('boom')\n"
        "cli.lint_files = crash\n"
        "sys.argv = ['schemaguard', 'check', '.']\n"
        "cli.main()\n"
    )
    result = in_subprocess(["-c", code], "utf-8")
    assert result.returncode == 2
    assert b"boom" in result.stderr
