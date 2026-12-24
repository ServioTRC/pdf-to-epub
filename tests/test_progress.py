"""Pruebas de pdf2epub.progress."""

from __future__ import annotations

import io

from pdf2epub.progress import Progress


def test_no_terminal_once_lineas_con_0_y_100_por_ciento() -> None:
    stream = io.StringIO()
    progress = Progress(stream=stream, enabled=True)
    progress.start("X", 20)
    for _ in range(20):
        progress.advance()

    lines = [line for line in stream.getvalue().split("\n") if line]
    assert len(lines) == 11
    assert "(0%)" in lines[0]
    assert "(100%)" in lines[-1]


def test_enabled_false_no_escribe_nada() -> None:
    stream = io.StringIO()
    progress = Progress(stream=stream, enabled=False)
    progress.start("X", 20)
    for _ in range(20):
        progress.advance()
    progress.finish()
    assert stream.getvalue() == ""


def test_advance_no_supera_el_total() -> None:
    stream = io.StringIO()
    progress = Progress(stream=stream, enabled=True)
    progress.start("Y", 10)
    progress.advance(50)
    assert "10/10" in stream.getvalue()


def test_no_terminal_nunca_repite_porcentaje() -> None:
    stream = io.StringIO()
    progress = Progress(stream=stream, enabled=True)
    progress.start("Z", 3)
    progress.advance()
    progress.advance()
    progress.advance()
    progress.finish()

    percents = []
    for line in stream.getvalue().split("\n"):
        if not line:
            continue
        start = line.index("(") + 1
        end = line.index("%")
        percents.append(int(line[start:end]))
    assert percents == sorted(set(percents))


def test_finish_no_repite_el_100_por_ciento_si_ya_se_escribio() -> None:
    stream = io.StringIO()
    progress = Progress(stream=stream, enabled=True)
    progress.start("W", 2)
    progress.advance(2)
    before = stream.getvalue()
    progress.finish()
    assert stream.getvalue() == before
