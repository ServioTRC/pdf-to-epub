"""Pruebas de `pdf2epub.reflow.extract` (tarea 13, §5.18 de design.md)."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from pdf2epub.options import Options
from pdf2epub.progress import Progress
from pdf2epub.reflow import extract
from pdf2epub.reflow.extract import extract_document, page_to_blocks
from pdf2epub.reflow.text import runs_text
from pdf_factory import make_hyphenated_pdf, make_text_pdf


def _span(
    text: str, *, bbox, size: float = 10.0, flags: int = 0, font: str = "Times-Roman"
) -> dict:
    """Construye un span mínimo con el esquema real de PyMuPDF Layout."""
    return {"text": text, "size": size, "flags": flags, "font": font, "bbox": list(bbox)}


def _textline(spans: list[dict]) -> dict:
    bbox = [
        min(s["bbox"][0] for s in spans),
        min(s["bbox"][1] for s in spans),
        max(s["bbox"][2] for s in spans),
        max(s["bbox"][3] for s in spans),
    ]
    return {"bbox": bbox, "spans": spans}


def _box(boxclass: str, bbox, *, textlines=None, table=None) -> dict:
    return {
        "x0": bbox[0],
        "y0": bbox[1],
        "x1": bbox[2],
        "y1": bbox[3],
        "boxclass": boxclass,
        "textlines": textlines,
        "table": table,
    }


def _page_json(boxes: list[dict]) -> dict:
    return {"page_number": 1, "width": 420, "height": 595, "boxes": boxes}


@pytest.fixture
def sample_page(tmp_path):
    """Primera página real de `make_text_pdf(with_figure=True)`, para `render_clip`."""
    pdf_path = make_text_pdf(tmp_path / "texto.pdf", with_figure=True)
    doc = pymupdf.open(pdf_path, filetype="pdf")
    try:
        yield doc[0]
    finally:
        doc.close()


def _to_blocks(sample_page, img_dir: Path, boxes: list[dict]):
    img_dir.mkdir(exist_ok=True)
    return page_to_blocks(
        _page_json(boxes), sample_page, img_dir, max_side=600, quality=85, grayscale=False
    )


class TestPageToBlocks:
    def test_page_header_no_block(self, sample_page, tmp_path):
        box = _box(
            "page-header",
            (40, 24, 123, 30),
            textlines=[_textline([_span("MI LIBRO DE PRUEBA", bbox=(40, 24, 123, 30), size=8)])],
        )
        blocks = _to_blocks(sample_page, tmp_path / "img", [box])
        assert blocks == []

    def test_heading_22pt(self, sample_page, tmp_path):
        box = _box(
            "section-header",
            (40, 63, 146, 85),
            textlines=[_textline([_span("Capítulo 1", bbox=(40, 63, 146, 85), size=22, flags=16)])],
        )
        blocks = _to_blocks(sample_page, tmp_path / "img", [box])
        assert len(blocks) == 1
        assert blocks[0].kind == "heading"
        assert blocks[0].size == 22.0
        assert runs_text(blocks[0].runs) == "Capítulo 1"

    def test_text_two_paragraphs(self, sample_page, tmp_path):
        """Spans sin `origin` (rama antigua, basada en el hueco entre cajas de línea)."""
        line_a = _textline([_span("Primer párrafo de prueba.", bbox=(40, 100, 300, 112))])
        line_b = _textline([_span("Segundo párrafo distinto.", bbox=(40, 170, 300, 182))])
        box = _box("text", (40, 100, 300, 182), textlines=[line_a, line_b])
        blocks = _to_blocks(sample_page, tmp_path / "img", [box])
        assert len(blocks) == 2
        assert all(b.kind == "paragraph" for b in blocks)
        assert runs_text(blocks[0].runs) == "Primer párrafo de prueba."
        assert runs_text(blocks[1].runs) == "Segundo párrafo distinto."

    def test_text_two_paragraphs_with_baseline(self, sample_page, tmp_path):
        """Spans con `origin` (rama nueva, basada en la distancia entre líneas base).

        Dos líneas de un párrafo (líneas base cada 14 pt) y un salto grande (30 pt)
        antes de la línea del segundo párrafo deben dar 2 bloques `paragraph`.
        """

        def span_with_origin(text: str, *, x0: float, y_baseline: float, y1: float) -> dict:
            sp = _span(text, bbox=(x0, y_baseline - 10, x0 + 200, y1), size=10.0)
            sp["origin"] = [x0, y_baseline]
            return sp

        line_a1 = _textline([span_with_origin("Primer párrafo,", x0=40, y_baseline=100, y1=110)])
        line_a2 = _textline([span_with_origin("dos líneas.", x0=40, y_baseline=114, y1=124)])
        line_b = _textline(
            [span_with_origin("Segundo párrafo distinto.", x0=40, y_baseline=144, y1=154)]
        )
        box = _box("text", (40, 90, 300, 154), textlines=[line_a1, line_a2, line_b])
        blocks = _to_blocks(sample_page, tmp_path / "img", [box])
        assert len(blocks) == 2
        assert all(b.kind == "paragraph" for b in blocks)
        assert runs_text(blocks[0].runs) == "Primer párrafo, dos líneas."
        assert runs_text(blocks[1].runs) == "Segundo párrafo distinto."

    def test_picture_big_enough(self, sample_page, tmp_path):
        box = _box("picture", (40, 100, 380, 270))  # 340 x 170 pt
        img_dir = tmp_path / "img"
        blocks = _to_blocks(sample_page, img_dir, [box])
        assert len(blocks) == 1
        assert blocks[0].kind == "figure"
        assert blocks[0].image == "i0001_01.jpg"
        assert (img_dir / "i0001_01.jpg").exists()

    def test_picture_too_small_is_ignored(self, sample_page, tmp_path):
        box = _box("picture", (40, 500, 50, 510))  # 10 x 10 pt
        blocks = _to_blocks(sample_page, tmp_path / "img", [box])
        assert blocks == []

    def test_table_extract(self, sample_page, tmp_path):
        box = _box(
            "table",
            (40, 300, 380, 400),
            table={"extract": [["A", None], ["", ""], ["1", "x\ny"]]},
        )
        blocks = _to_blocks(sample_page, tmp_path / "img", [box])
        assert len(blocks) == 1
        assert blocks[0].kind == "table"
        assert blocks[0].rows == [["A", ""], ["1", "x\ny"]]

    def test_list_item_strips_bullet(self, sample_page, tmp_path):
        box = _box(
            "list-item",
            (40, 100, 200, 112),
            textlines=[_textline([_span("• uno", bbox=(40, 100, 200, 112))])],
        )
        blocks = _to_blocks(sample_page, tmp_path / "img", [box])
        assert len(blocks) == 1
        assert blocks[0].kind == "list_item"
        assert runs_text(blocks[0].runs) == "uno"

    def test_footnote_is_note(self, sample_page, tmp_path):
        box = _box(
            "footnote",
            (40, 500, 200, 512),
            textlines=[_textline([_span("Nota al pie.", bbox=(40, 500, 200, 512))])],
        )
        blocks = _to_blocks(sample_page, tmp_path / "img", [box])
        assert len(blocks) == 1
        assert blocks[0].kind == "note"

    def test_unknown_class_is_paragraph(self, sample_page, tmp_path):
        box = _box(
            "unknown-thing",
            (40, 100, 300, 112),
            textlines=[_textline([_span("Texto raro.", bbox=(40, 100, 300, 112))])],
        )
        blocks = _to_blocks(sample_page, tmp_path / "img", [box])
        assert len(blocks) == 1
        assert blocks[0].kind == "paragraph"


def _all_blocks(pages):
    return [b for blocks in pages for b in blocks]


@pytest.mark.parametrize("jobs", [1, 2])
def test_extract_document_text_pdf(tmp_path, monkeypatch, jobs):
    pdf_path = make_text_pdf(tmp_path / "texto.pdf", with_figure=True)
    doc = pymupdf.open(pdf_path, filetype="pdf")
    page_count = doc.page_count
    doc.close()
    indices = list(range(page_count))
    img_dir = tmp_path / "images"
    img_dir.mkdir()

    if jobs == 2:
        monkeypatch.setattr(extract, "CHUNK_PAGES", 2)

    options = Options(jobs=jobs)
    pages = extract_document(pdf_path, indices, img_dir, options, Progress(enabled=False))

    assert len(pages) == page_count
    blocks = _all_blocks(pages)
    assert all("MI LIBRO DE PRUEBA" not in runs_text(b.runs) for b in blocks)
    headings = [b for b in blocks if b.kind == "heading"]
    assert any(runs_text(h.runs) == "Capítulo 1" for h in headings)
    paragraphs = [b for b in blocks if b.kind == "paragraph"]
    assert any(
        "La conversión de documentos requiere reconstruir párrafos completos" in runs_text(p.runs)
        for p in paragraphs
    )
    figures = [b for b in blocks if b.kind == "figure"]
    assert len(figures) >= 1

    # 3 capítulos x 2 secciones x 2 párrafos (§10.1, `make_text_pdf`). Si el número real
    # no es 12, no forzamos la prueba: informamos de cuántos hay y de su texto, para que
    # quien revise el fallo vea si se perdió, se partió o se duplicó algún párrafo.
    assert len(paragraphs) == 12, (
        f"se esperaban 12 párrafos y hay {len(paragraphs)}: "
        f"{[runs_text(p.runs) for p in paragraphs]}"
    )


def test_extract_document_hyphenated(tmp_path):
    """Las 3 líneas (unidas por `split_paragraphs` mediante las líneas base, §6.6)
    forman un solo bloque `paragraph`, sin duplicar el guion de corte de palabra."""
    pdf_path = make_hyphenated_pdf(tmp_path / "guiones.pdf")
    img_dir = tmp_path / "images"
    img_dir.mkdir()
    options = Options(jobs=1)
    pages = extract_document(pdf_path, [0], img_dir, options, Progress(enabled=False))

    assert len(pages) == 1
    paragraphs = [b for b in pages[0] if b.kind == "paragraph"]
    assert len(paragraphs) == 1
    full_text = runs_text(paragraphs[0].runs)
    assert "conversión" in full_text
    assert "electrónicos" in full_text
