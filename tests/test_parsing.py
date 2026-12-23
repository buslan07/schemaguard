import pytest
from pglast import ast

from schemaguard.parsing import SqlSyntaxError, parse
from schemaguard.source import Span


def slices(text: str, spans: tuple[Span, ...]) -> list[str]:
    return [text[span.start : span.end] for span in spans]


def test_statement_spans_exclude_comments_and_semicolons() -> None:
    text = "-- один 😀\nSELECT 1;\n/* two */ SELECT 'é' ; -- end\nSELECT 3"
    parsed = parse(text)
    assert slices(text, tuple(s.span for s in parsed.statements)) == [
        "SELECT 1",
        "SELECT 'é'",
        "SELECT 3",
    ]
    assert slices(text, parsed.comments) == ["-- один 😀", "/* two */", "-- end"]


@pytest.mark.parametrize("text", ["", "-- only a comment", ";;"])
def test_files_without_statements(text: str) -> None:
    assert parse(text).statements == ()


@pytest.mark.parametrize(
    "header",
    [
        "ALTER TABLE t",
        "ALTER TABLE IF EXISTS ONLY app.t",
        "ALTER TABLE ONLY (app.t)",
        "ALTER TABLE t *",
        'ALTER TABLE "таблица"."t, u"',
    ],
)
def test_alter_actions_are_located_individually(header: str) -> None:
    actions = [
        "ADD COLUMN a numeric(10, 2) DEFAULT round(1.5, 0)",
        "ADD COLUMN b int[] DEFAULT ARRAY[1, 2]",
        "ADD CHECK (a IN (1, 2))",
        "DROP COLUMN c",
    ]
    text = header + "\n  " + ",\n  ".join(actions) + ";"
    (statement,) = parse(text).statements
    assert isinstance(statement.node, ast.AlterTableStmt)
    assert slices(text, statement.action_spans) == actions


def test_syntax_error_reports_the_offset() -> None:
    text = "-- é\nSELECT 1;\nALTER TABEL t;"
    with pytest.raises(SqlSyntaxError) as caught:
        parse(text)
    assert "TABEL" in caught.value.message
    assert caught.value.offset == text.index("TABEL")
