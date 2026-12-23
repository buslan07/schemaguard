"""Runs the shell script of action.yml without GitHub."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ACTION = Path(__file__).resolve().parent.parent / "action.yml"
GIT_BASH = Path("C:/Program Files/Git/bin/bash.exe")
BASH = str(GIT_BASH) if GIT_BASH.exists() else shutil.which("bash")

pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")


def run_check_step(cwd: Path, **inputs: str) -> subprocess.CompletedProcess[str]:
    """Run the last step with a stub that prints its arguments, one per line."""
    assert BASH is not None
    action = yaml.safe_load(ACTION.read_text(encoding="utf-8"))
    script = action["runs"]["steps"][-1]["run"]
    folder = cwd / "schemaguard" / "bin"
    folder.mkdir(parents=True)
    stub = folder / "schemaguard"
    stub.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\nexit 1\n', encoding="utf-8", newline="\n")
    stub.chmod(0o755)
    defaults = {name: spec.get("default", "") for name, spec in action["inputs"].items()}
    env = {
        f"INPUT_{name.upper().replace('-', '_')}": value
        for name, value in {**defaults, **inputs}.items()
    }
    return subprocess.run(
        [BASH, "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
        cwd=cwd,
        env={**os.environ, **env, "RUNNER_TEMP": cwd.as_posix()},
        capture_output=True,
        text=True,
        check=False,
    )


def test_defaults_and_several_paths(tmp_path: Path) -> None:
    result = run_check_step(tmp_path, paths="migrations\ndb/more files\n\n")
    assert result.stdout.splitlines() == [
        "check",
        "--format",
        "text",
        "--",
        "migrations",
        "db/more files",
    ], result.stderr
    assert result.returncode == 1


def test_all_inputs_and_no_shell_injection(tmp_path: Path) -> None:
    inputs = {
        "paths": "$(touch pwned); touch pwned",
        "format": "sarif",
        "output": "out.sarif",
        "fail_on": "never",
        "config": "a b.toml",
    }
    result = run_check_step(tmp_path, **inputs)
    assert result.stdout.splitlines() == [
        "check",
        "--format",
        "sarif",
        "--output",
        "out.sarif",
        "--fail-on",
        "never",
        "--config",
        "a b.toml",
        "--",
        "$(touch pwned); touch pwned",
    ], result.stderr
    assert not (tmp_path / "pwned").exists()
