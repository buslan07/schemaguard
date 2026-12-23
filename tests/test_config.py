from pathlib import Path

import pytest

from schemaguard.config import Config, ConfigError, FailOn, load_config
from schemaguard.rules import Severity
from tests.helpers import lint

FULL = """
target-version = 12
assume-transaction = true
fail-on = "warning"
disable = ["SG001"]
exclude = ["legacy/"]
severity = { SG012 = "error" }
"""


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_all_settings_are_read(tmp_path: Path) -> None:
    write(tmp_path / "schemaguard.toml", FULL)
    assert load_config(None, tmp_path) == Config(
        target_version=12,
        assume_transaction=True,
        fail_on=FailOn.WARNING,
        disable=frozenset({"SG001"}),
        exclude=("legacy/",),
        severity={"SG012": Severity.ERROR},
        root=tmp_path.resolve(),
    )


def test_pyproject_table(tmp_path: Path) -> None:
    write(tmp_path / "pyproject.toml", f"[tool.schemaguard]{FULL}")
    assert load_config(None, tmp_path).target_version == 12


def test_defaults_without_a_file(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    assert load_config(None, tmp_path) == Config(root=tmp_path)


def test_nearest_file_wins_and_unrelated_pyproject_is_skipped(tmp_path: Path) -> None:
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    write(tmp_path / "schemaguard.toml", "target-version = 13")
    write(nested / "pyproject.toml", "[project]\nname = 'x'")
    config = load_config(None, nested)
    assert (config.target_version, config.root) == (13, tmp_path.resolve())
    write(tmp_path / "a" / "schemaguard.toml", "target-version = 14")
    assert load_config(None, nested).target_version == 14


def test_search_stops_at_the_repository_root(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    (repository / ".git").mkdir(parents=True)
    write(tmp_path / "schemaguard.toml", "target-version = 13")
    assert load_config(None, repository).target_version == Config().target_version


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("target-version = 9", "from 10 to 18"),
        ("target-version = '15'", "whole number"),
        ("target-version = true", "whole number"),
        ("assume-transaction = 1", "true or false"),
        ("fail-on = 'fatal'", "fail-on must be one of: error, warning, info, never"),
        ("disable = 'SG001'", "list of strings"),
        ("disable = ['SG999']", "unknown rule in disable: SG999"),
        ("exclude = [1]", "list of strings"),
        ("severity = 'error'", "severity must be a table"),
        ("severity = { SG999 = 'error' }", "unknown rule in severity: SG999"),
        ("severity = { SG001 = 'never' }", "severity.SG001 must be one of"),
        ("target_version = 15", "unknown setting: target_version"),
        ("target-version = ", "Invalid value"),
    ],
)
def test_mistakes_are_errors(tmp_path: Path, text: str, message: str) -> None:
    path = write(tmp_path / "schemaguard.toml", text)
    with pytest.raises(ConfigError, match=message):
        load_config(path, tmp_path)


def test_explicit_file_must_exist_and_have_settings(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="cannot read"):
        load_config(tmp_path / "missing.toml", tmp_path)
    with pytest.raises(ConfigError, match=r"no \[tool.schemaguard\]"):
        load_config(write(tmp_path / "pyproject.toml", ""), tmp_path)


def test_linter_applies_disable_and_severity() -> None:
    sql = "DROP TABLE users"
    assert [f.rule_id for f in lint(sql, disable=frozenset({"SG012"}))] == ["SG001"]
    findings = lint(sql, severity={"SG001": Severity.INFO})
    assert {f.rule_id: f.severity for f in findings}["SG001"] is Severity.INFO


@pytest.mark.parametrize(
    ("fail_on", "failing"),
    [
        (FailOn.ERROR, {"error"}),
        (FailOn.WARNING, {"error", "warning"}),
        (FailOn.INFO, {"error", "warning", "info"}),
        (FailOn.NEVER, set()),
    ],
)
def test_fail_on_threshold(fail_on: FailOn, failing: set[str]) -> None:
    assert {s.value for s in Severity if fail_on.reached_by(s)} == failing
