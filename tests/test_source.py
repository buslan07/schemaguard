from pathlib import Path

import pytest

from schemaguard.source import Position, SourceError, SourceFile, decode_sql, read_source


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_position_counts_lines_for_both_newline_styles(newline: str) -> None:
    text = newline.join(["first", "second", "third"])
    source = SourceFile("a.sql", text)
    assert source.position(0) == Position(1, 1)
    assert source.position(text.index("second")) == Position(2, 1)
    assert source.position(text.index("ird")) == Position(3, 3)


def test_columns_count_code_points_not_bytes() -> None:
    text = "-- привет 😀\nй x"
    assert SourceFile("a.sql", text).position(text.index("x")) == Position(2, 3)


def test_byte_order_mark_is_dropped() -> None:
    assert decode_sql(b"\xef\xbb\xbfSELECT 1") == "SELECT 1"


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ("SELECT 1".encode("utf-16"), "not valid UTF-8"),
        ("-- привет".encode("cp1251"), "not valid UTF-8"),
        (b"SELECT 1;\0DROP TABLE users;", "NUL"),
    ],
)
def test_undecodable_content_is_rejected(data: bytes, message: str) -> None:
    with pytest.raises(SourceError, match=message):
        decode_sql(data)


def test_missing_file_is_a_source_error(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="cannot read file"):
        read_source(tmp_path / "missing.sql", "missing.sql")
