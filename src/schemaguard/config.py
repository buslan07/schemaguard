"""Linter settings."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from schemaguard.rules import Severity

SUPPORTED_VERSIONS = range(10, 19)
DEFAULT_TARGET_VERSION = 15
"""The oldest major release supported by the PostgreSQL project in December 2026."""


@dataclass(frozen=True)
class Config:
    target_version: int = DEFAULT_TARGET_VERSION
    assume_transaction: bool = False
    disable: frozenset[str] = frozenset()
    severity: Mapping[str, Severity] = field(default_factory=dict)
