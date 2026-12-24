"""Pruebas de pdf2epub.epub.xmlutil."""

from __future__ import annotations

from pdf2epub.epub.xmlutil import escape_attr, escape_text, strip_invalid_xml_chars


def test_escape_text_basic() -> None:
    assert escape_text("a & b < c > d") == "a &amp; b &lt; c &gt; d"


def test_escape_attr_basic() -> None:
    assert escape_attr("\"x'") == "&quot;x&#39;"


def test_strip_invalid_xml_chars_removes_control_and_surrogate() -> None:
    assert strip_invalid_xml_chars("a\x00b\x0bc\ud800d") == "abcd"


def test_strip_invalid_xml_chars_keeps_tab_and_newline() -> None:
    assert strip_invalid_xml_chars("\t\n") == "\t\n"


def test_escape_text_strips_invalid_before_escaping() -> None:
    assert escape_text("a\x00&\x0b<b") == "a&amp;&lt;b"


def test_escape_attr_strips_invalid_before_escaping() -> None:
    assert escape_attr('a\x00"b\x0b') == "a&quot;b"


def test_strip_invalid_xml_chars_keeps_normal_text() -> None:
    assert strip_invalid_xml_chars("Halo: Escalación") == "Halo: Escalación"
