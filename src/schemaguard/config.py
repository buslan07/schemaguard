"""Settings and the configuration file.

Settings live in ``schemaguard.toml`` (top level) or in the ``[tool.schemaguard]``
table of ``pyproject.toml``. Mistakes in the file are errors: a silently ignored
typo could turn a check off without anyone noticing.
"""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, TypeVar

from schemaguard.rules import Severity, all_rules

SUPPORTED_VERSIONS = range(10, 19)
DEFAULT_TARGET_VERSION = 15
"""The oldest major release supported by the PostgreSQL project in December 2026."""

_KEYS = frozenset(
    {"target-version", "assume-transaction", "fail-on", "disable", "exclude", "severity"}
)

ChoiceT = TypeVar("ChoiceT", bound=StrEnum)


class FailOn(StrEnum):
    """The lowest severity that makes ``check`` exit with status 1."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    NEVER = "never"

    def reached_by(self, severity: Severity) -> bool:
        return self is not FailOn.NEVER and severity.rank >= Severity(self.value).rank


class ConfigError(Exception):
    """The configuration file is missing, unreadable or invalid."""


@dataclass(frozen=True)
class Config:
    target_version: int = DEFAULT_TARGET_VERSION
    assume_transaction: bool = False
    fail_on: FailOn = FailOn.ERROR
    disable: frozenset[str] = frozenset()
    exclude: tuple[str, ...] = ()
    severity: Mapping[str, Severity] = field(default_factory=dict)
    root: Path = field(default_factory=Path.cwd)
    """The directory that ``exclude`` patterns are relative to."""


def load_config(explicit: Path | None, start: Path) -> Config:
    """Load the given file, or the nearest one in ``start`` and its parents."""
    if explicit is not None:
        table = _read_table(explicit)
        if table is None:
            raise ConfigError(f"{explicit.name}: no [tool.schemaguard] table")
        return _build(table, explicit)
    for directory in (start, *start.parents):
        for name in ("schemaguard.toml", "pyproject.toml"):
            path = directory / name
            if path.is_file() and (table := _read_table(path)) is not None:
                return _build(table, path)
        if (directory / ".git").exists():
            break
    return Config(root=start)


def _read_table(path: Path) -> dict[str, Any] | None:
    try:
        document = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as error:
        raise ConfigError(f"cannot read {path.name}: {error.strerror or error}") from error
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ConfigError(f"{path.name}: {error}") from error
    if path.name != "pyproject.toml":
        return document
    table = document.get("tool", {}).get("schemaguard")
    if table is not None and not isinstance(table, dict):
        raise ConfigError(f"{path.name}: tool.schemaguard must be a table")
    return table


def _build(table: dict[str, Any], path: Path) -> Config:
    try:
        return _parse(table, path.resolve().parent)
    except ValueError as error:
        raise ConfigError(f"{path.name}: {error}") from error


def _parse(table: dict[str, Any], root: Path) -> Config:
    if unknown := sorted(table.keys() - _KEYS):
        raise ValueError(f"unknown setting: {', '.join(unknown)}")

    assume_transaction = table.get("assume-transaction", False)
    if not isinstance(assume_transaction, bool):
        raise ValueError("assume-transaction must be true or false")
    severity = table.get("severity", {})
    if not isinstance(severity, dict):
        raise ValueError("severity must be a table of rule IDs")

    return Config(
        target_version=parse_target_version(table.get("target-version", DEFAULT_TARGET_VERSION)),
        assume_transaction=assume_transaction,
        fail_on=_choice(FailOn, table.get("fail-on", FailOn.ERROR), "fail-on"),
        disable=frozenset(_known_rules(_strings(table, "disable"), "disable")),
        exclude=tuple(_strings(table, "exclude")),
        severity={
            rule_id: _choice(Severity, value, f"severity.{rule_id}")
            for rule_id, value in zip(
                _known_rules(list(severity), "severity"), severity.values(), strict=True
            )
        },
        root=root,
    )


def parse_target_version(value: object) -> int:
    if type(value) is not int or value not in SUPPORTED_VERSIONS:
        raise ValueError(
            f"target-version must be a whole number from {SUPPORTED_VERSIONS.start} "
            f"to {SUPPORTED_VERSIONS.stop - 1}"
        )
    return value


def _strings(table: dict[str, Any], key: str) -> list[str]:
    value = table.get(key, [])
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{key} must be a list of strings")
    return value


def _known_rules(rule_ids: list[str], key: str) -> list[str]:
    if unknown := [rule_id for rule_id in rule_ids if rule_id not in all_rules()]:
        raise ValueError(f"unknown rule in {key}: {', '.join(unknown)}")
    return rule_ids


def _choice(kind: type[ChoiceT], value: object, key: str) -> ChoiceT:
    try:
        return kind(str(value))
    except ValueError:
        raise ValueError(f"{key} must be one of: {', '.join(kind)}") from None
