"""Pruebas de pdf2epub.reflow.ir y pdf2epub.reflow.text."""

from __future__ import annotations

import random

from pdf2epub.reflow.ir import Line, Run
from pdf2epub.reflow.text import (
    TERMINAL_CHARS,
    finalize_runs,
    join_lines,
    line_from_spans,
    merge_runs,
    normalize_text,
    round_half,
    runs_text,
    span_is_bold,
    span_is_italic,
    split_paragraphs,
    strip_bullet,
)


def _span(
    text: str,
    x0: float,
    x1: float,
    *,
    size: float = 10.0,
    flags: int = 0,
    font: str = "Arial",
    y0: float = 0.0,
    y1: float = 12.0,
    origin: tuple[float, float] | None = None,
) -> dict:
    span = {"text": text, "size": size, "flags": flags, "font": font, "bbox": (x0, y0, x1, y1)}
    if origin is not None:
        span["origin"] = origin
    return span


def _line(
    runs: list[Run],
    *,
    y0: float = 0.0,
    height: float = 12.0,
    x1: float = 300.0,
    size: float = 10.0,
    baseline: float | None = None,
) -> Line:
    return Line(bbox=(0.0, y0, x1, y0 + height), runs=runs, size=size, baseline=baseline)


# --- normalize_text --------------------------------------------------------


def test_normalize_text_ligature_and_control_chars():
    assert normalize_text("\ufb01n\tde\x0bl\u00ednea") == "fin de l\u00ednea"


def test_normalize_text_keeps_soft_hyphen():
    assert normalize_text("a\u00adb") == "a\u00adb"


# --- span_is_bold / span_is_italic -----------------------------------------


def test_span_is_bold_true_by_flags():
    span = _span("x", 0, 10, flags=20, font="Times-Bold")
    assert span_is_bold(span) is True


def test_span_is_bold_true_by_font_name():
    span = _span("x", 0, 10, flags=0, font="QTypePro-SeextBold")
    assert span_is_bold(span) is True


def test_span_is_bold_false():
    span = _span("x", 0, 10, flags=4, font="Times-Roman")
    assert span_is_bold(span) is False


def test_span_is_italic_true_by_flags():
    span = _span("x", 0, 10, flags=6, font="Times-Italic")
    assert span_is_italic(span) is True


def test_span_is_italic_true_by_suffix():
    span = _span("x", 0, 10, flags=4, font="ITCFranklinGothicStd-BkCdIt")
    assert span_is_italic(span) is True


def test_span_is_italic_false_regular_font():
    span = _span("x", 0, 10, flags=4, font="BlenderPro-Book")
    assert span_is_italic(span) is False


def test_span_is_italic_false_no_hint():
    span = _span("x", 0, 10, flags=0, font="Item-Regular")
    assert span_is_italic(span) is False


# --- line_from_spans ---------------------------------------------------


def test_line_from_spans_inserts_space_on_gap():
    s1 = _span("Heavy Machinery", 0, 200, size=5.5)
    s2 = _span("ENTERED SERVICE", 230, 400, size=5.5)
    line = line_from_spans([s1, s2])
    assert line is not None
    assert runs_text(line.runs) == "Heavy Machinery ENTERED SERVICE"


def test_line_from_spans_no_space_when_contiguous():
    s1 = _span("foo", 0, 100)
    s2 = _span("bar", 100, 200)
    line = line_from_spans([s1, s2])
    assert line is not None
    assert runs_text(line.runs) == "foobar"


def test_line_from_spans_blank_spans_give_none():
    assert line_from_spans([_span("   ", 0, 10)]) is None
    assert line_from_spans([]) is None


def test_line_from_spans_bbox_and_size():
    s1 = _span("foo", 10, 60, size=8.0, y0=5, y1=15)
    s2 = _span("bar", 60, 110, size=12.0, y0=0, y1=20)
    line = line_from_spans([s1, s2])
    assert line is not None
    assert line.bbox == (10, 0, 110, 20)
    assert line.size == 12.0


def test_line_from_spans_baseline_from_largest_span_origin():
    s1 = _span("foo", 10, 60, size=8.0, origin=(10.0, 18.0))
    s2 = _span("bar", 60, 110, size=12.0, origin=(60.0, 20.0))
    line = line_from_spans([s1, s2])
    assert line is not None
    assert line.baseline == 20.0


def test_line_from_spans_baseline_none_without_origin():
    s1 = _span("foo", 10, 60, size=8.0)
    s2 = _span("bar", 60, 110, size=12.0)
    line = line_from_spans([s1, s2])
    assert line is not None
    assert line.baseline is None


# --- join_lines --------------------------------------------------------


def test_join_lines_hyphenated_lowercase_join():
    result = join_lines([[Run("conver-")], [Run("si\u00f3n del texto")]])
    assert runs_text(result) == "conversi\u00f3n del texto"


def test_join_lines_plain_space():
    result = join_lines([[Run("Hola")], [Run("mundo")]])
    assert runs_text(result) == "Hola mundo"


def test_join_lines_hyphen_before_uppercase_kept():
    result = join_lines([[Run("anti-")], [Run("American")]])
    assert runs_text(result) == "anti-American"


def test_join_lines_soft_hyphen_join():
    result = join_lines([[Run("conver\u00ad")], [Run("si\u00f3n")]])
    assert runs_text(result) == "conversi\u00f3n"


def test_join_lines_preserves_style_runs():
    result = join_lines(
        [[Run("texto "), Run("en cursiva", italic=True)], [Run("sigue", italic=True)]]
    )
    assert result == [Run("texto "), Run("en cursiva sigue", italic=True)]


def test_join_lines_collapses_extra_whitespace():
    result = join_lines([[Run("fin.  ")], [Run("   Otra")]])
    assert runs_text(result) == "fin. Otra"


def test_join_lines_whitespace_only_run_between_hyphen_and_word():
    result = join_lines([[Run("conver- "), Run(" ", italic=True)], [Run("sión")]])
    assert runs_text(result) == "conversión"


def test_join_lines_whitespace_only_run_between_words():
    result = join_lines([[Run("Hola")], [Run(" ", italic=True), Run(" mundo")]])
    assert runs_text(result) == "Hola mundo"


# --- split_paragraphs ----------------------------------------------------


def test_split_paragraphs_small_gaps_stay_together():
    lines = [_line([Run(f"linea {i}")], y0=i * 14.0, height=12.0, x1=290.0) for i in range(4)]
    result = split_paragraphs(lines, box_x1=300.0)
    assert len(result) == 1
    assert len(result[0]) == 4


def test_split_paragraphs_large_gap_splits():
    lines = [
        _line([Run("uno")], y0=0.0, height=12.0, x1=290.0),
        _line([Run("dos")], y0=14.0, height=12.0, x1=290.0),
        _line([Run("tres")], y0=36.0, height=12.0, x1=290.0),
    ]
    result = split_paragraphs(lines, box_x1=300.0)
    assert len(result) == 2
    assert [runs_text(ln.runs) for ln in result[0]] == ["uno", "dos"]
    assert [runs_text(ln.runs) for ln in result[1]] == ["tres"]


def test_split_paragraphs_short_terminal_line_splits():
    lines = [
        _line([Run("Fin del parrafo.")], y0=0.0, height=12.0, x1=250.0, size=10.0),
        _line([Run("Otro parrafo")], y0=12.0, height=12.0, x1=290.0, size=10.0),
    ]
    result = split_paragraphs(lines, box_x1=300.0)
    assert len(result) == 2


def test_split_paragraphs_single_line():
    lines = [_line([Run("sola")])]
    assert split_paragraphs(lines, box_x1=300.0) == [lines]


def test_split_paragraphs_baseline_small_pitch_stays_together():
    # Como en la enciclopedia: cajas de alturas distintas (ajustadas a los
    # glifos) pero líneas base regulares cada 15 pt con letra de 9.2 pt.
    heights = [7.1, 5.6, 9.2]
    baselines = [100.0, 115.0, 130.0]
    lines = [
        _line(
            [Run(f"linea {i}")],
            y0=baselines[i] - heights[i],
            height=heights[i],
            x1=295.0,
            size=9.2,
            baseline=baselines[i],
        )
        for i in range(3)
    ]
    result = split_paragraphs(lines, box_x1=300.0)
    assert len(result) == 1
    assert len(result[0]) == 3


def test_split_paragraphs_baseline_large_pitch_splits():
    baselines = [100.0, 114.0, 128.0, 150.0, 164.0]
    lines = [
        _line([Run(f"linea {i}")], y0=b - 10.0, height=12.0, x1=295.0, size=10.0, baseline=b)
        for i, b in enumerate(baselines)
    ]
    result = split_paragraphs(lines, box_x1=300.0)
    assert len(result) == 2
    assert [ln.baseline for ln in result[0]] == [100.0, 114.0, 128.0]
    assert [ln.baseline for ln in result[1]] == [150.0, 164.0]


def test_split_paragraphs_baseline_two_lines_split():
    lines = [
        _line([Run("uno")], y0=90.0, height=12.0, x1=295.0, size=10.0, baseline=100.0),
        _line([Run("dos")], y0=120.0, height=12.0, x1=295.0, size=10.0, baseline=130.0),
    ]
    result = split_paragraphs(lines, box_x1=300.0)
    assert len(result) == 2


# --- finalize_runs -------------------------------------------------------


def test_finalize_runs_example():
    result = finalize_runs([Run("  a  "), Run(" b\u00ad", italic=True)])
    assert result == [Run("a "), Run("b", italic=True)]


def test_finalize_runs_empty_or_blank():
    assert finalize_runs([]) == []
    assert finalize_runs([Run("   ")]) == []


# --- strip_bullet ----------------------------------------------------------


def test_strip_bullet_removes_marker():
    assert strip_bullet([Run("\u2022 elemento")]) == [Run("elemento")]


def test_strip_bullet_keeps_minus_number():
    assert strip_bullet([Run("-5 grados")]) == [Run("-5 grados")]


# --- merge_runs ------------------------------------------------------------


def test_merge_runs_combines_same_style_and_drops_empty():
    result = merge_runs([Run("a"), Run(""), Run("b"), Run("c", bold=True)])
    assert result == [Run("ab"), Run("c", bold=True)]


# --- round_half (contrato de §5.16, usado por structure.py) ---------------


def test_round_half_basic_cases():
    assert round_half(10.1) == 10.0
    assert round_half(10.3) == 10.5
    assert round_half(10.26) == 10.5


# --- propiedades auxiliares -------------------------------------------------


def test_terminal_chars_contains_expected_punctuation():
    assert {".", "!", "?", ";"} <= TERMINAL_CHARS


def test_join_lines_random_never_crashes():
    rng = random.Random(0)
    words = ["lorem", "ipsum", "conver-", "dolor", "anti-", "a\u00admet"]
    for _ in range(20):
        n_lines = rng.randint(1, 5)
        lines = [[Run(rng.choice(words))] for _ in range(n_lines)]
        result = join_lines(lines)
        assert isinstance(result, list)
