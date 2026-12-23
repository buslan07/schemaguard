"""Documentation of a rule, built from its metadata."""

from schemaguard.rules import Rule


def render_rule(rule: type[Rule]) -> str:
    """The Markdown page used by ``schemaguard explain`` and ``docs/rules``."""
    sections = [
        f"# {rule.id}: {rule.name}",
        rule.summary,
        f"Default severity: **{rule.severity.value}**",
        "## Why it is dangerous",
        rule.risk,
        "Example that is reported:",
        f"```sql\n{rule.unsafe_example}\n```",
        "## Safer alternative",
        rule.alternative,
        f"```sql\n{rule.safe_example}\n```",
    ]
    if rule.notes:
        sections += ["## Details and limitations", rule.notes]
    sections += [
        "## References",
        "\n".join(f"- [{reference.title}]({reference.url})" for reference in rule.references),
    ]
    return "\n\n".join(sections) + "\n"
