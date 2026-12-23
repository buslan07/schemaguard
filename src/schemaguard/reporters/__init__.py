"""Output formats."""

from collections.abc import Callable
from enum import StrEnum

from schemaguard.linter import Report
from schemaguard.reporters.json import render_json
from schemaguard.reporters.text import render_text


class OutputFormat(StrEnum):
    TEXT = "text"
    JSON = "json"


RENDERERS: dict[OutputFormat, Callable[[Report], str]] = {
    OutputFormat.TEXT: render_text,
    OutputFormat.JSON: render_json,
}
