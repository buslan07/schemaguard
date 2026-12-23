import pytest

from schemaguard.rules import Rule, all_rules
from schemaguard.rules.base import register
from tests.helpers import lint

RULES = list(all_rules().values())


def test_ids_are_consecutive_and_match_the_module_names() -> None:
    assert [rule.id for rule in RULES] == [f"SG{n:03}" for n in range(1, len(RULES) + 1)]
    for rule in RULES:
        module = rule.__module__.rsplit(".", 1)[-1]
        assert module == f"{rule.id}_{rule.name}".lower().replace("-", "_")


def test_duplicate_ids_are_rejected() -> None:
    with pytest.raises(ValueError, match="duplicate rule ID"):
        register(RULES[0])


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.id)
def test_metadata_is_complete(rule: type[Rule]) -> None:
    for text in (rule.summary, rule.risk, rule.alternative, rule.help):
        assert text.strip()
    assert rule.summary.endswith(".")
    assert rule.references
    assert all(ref.url.startswith("https://www.postgresql.org/docs/") for ref in rule.references)


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.id)
def test_documented_unsafe_example_is_reported(rule: type[Rule]) -> None:
    assert rule.id in {finding.rule_id for finding in lint(rule.unsafe_example)}


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.id)
def test_documented_safe_example_is_clean(rule: type[Rule]) -> None:
    assert lint(rule.safe_example) == []
