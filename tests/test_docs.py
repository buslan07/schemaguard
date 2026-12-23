import importlib.util
from pathlib import Path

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
