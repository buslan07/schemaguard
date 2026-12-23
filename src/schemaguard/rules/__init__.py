"""Built-in rules.

Every ``sg*.py`` module in this package is imported on start-up, so adding a rule
means adding one file.
"""

from importlib import import_module
from pkgutil import iter_modules

from schemaguard.rules.base import Rule, Severity, registered_rules

__all__ = ["Rule", "Severity", "all_rules"]


def all_rules() -> dict[str, type[Rule]]:
    """All rules by ID, in order."""
    for module in iter_modules(__path__):
        if module.name.startswith("sg"):
            import_module(f"{__name__}.{module.name}")
    return registered_rules()
