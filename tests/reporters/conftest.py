from pathlib import Path

import pytest

from schemaguard.config import Config
from schemaguard.linter import Report, lint_files


@pytest.fixture
def report(tmp_path: Path) -> Report:
    """Findings, a suppression and a syntax error in files with awkward contents."""
    base = tmp_path.resolve()
    files = {
        "001 é.sql": "\ufeff-- 😀 комментарий\r\nBEGIN;\r\nALTER TABLE t\r\n  DROP COLUMN é;\r\n",
        "002.sql": "-- schemaguard:ignore SG001, SG012\nDROP TABLE t;\n",
        "003.sql": "SELECT 1;\nDROP TABEL t;\n",
    }
    for name, text in files.items():
        (base / name).write_bytes(text.encode("utf-8"))
    return lint_files([base / name for name in files], Config(), base)


@pytest.fixture
def empty_report() -> Report:
    return Report(files=1)
