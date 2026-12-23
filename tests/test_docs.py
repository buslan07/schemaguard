import importlib.util
from pathlib import Path

from schemaguard.config import Config, load_config
from schemaguard.linter import lint_files
from schemaguard.reporters.text import render_text
from schemaguard.rules import Severity, all_rules

ROOT = Path(__file__).resolve().parent.parent


def test_generated_documentation_is_up_to_date() -> None:
    spec = importlib.util.spec_from_file_location(
        "generate_docs", ROOT / "scripts" / "generate_docs.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    files: dict[Path, str] = module.generated_files()

    for path, content in files.items():
        assert path.read_text(encoding="utf-8") == content, "run scripts/generate_docs.py"
    folder = ROOT / "docs" / "rules"
    assert set(folder.iterdir()) == {path for path in files if path.parent == folder}


def test_examples_give_the_documented_result() -> None:
    folder = ROOT / "examples" / "migrations"
    report = lint_files(sorted(folder.glob("*.sql")), Config(), folder)
    found = [(finding.path, finding.start.line, finding.rule_id) for finding in report.findings]
    unsafe = "002_add_status.sql"
    assert found == [
        (unsafe, 1, "SG012"),
        (unsafe, 2, "SG004"),
        (unsafe, 3, "SG005"),
        (unsafe, 5, "SG002"),
    ]
    assert report.suppressed == 1


def test_readme_shows_real_output() -> None:
    path = "examples/migrations/002_add_status.sql"
    expected = render_text(lint_files([ROOT / path], Config(), ROOT))
    for name in ("README.md", "README.ru.md"):
        block = f"$ schemaguard check {path}\n{expected}```"
        assert block in (ROOT / name).read_text(encoding="utf-8")


def test_russian_readme_lists_the_same_rules() -> None:
    text = (ROOT / "README.ru.md").read_text(encoding="utf-8")
    for rule in all_rules().values():
        row = f"| [{rule.id}](docs/rules/{rule.id}.md) | `{rule.name}` | {rule.severity.value} |"
        assert row in text


def test_readme_configuration_example_is_valid(tmp_path: Path) -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    path = tmp_path / "schemaguard.toml"
    path.write_text(text.split("```toml\n")[1].split("```")[0], encoding="utf-8")
    config = load_config(path, tmp_path)
    assert config.disable == {"SG010"}
    assert config.severity == {"SG012": Severity.ERROR}
