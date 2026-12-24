"""Pruebas del pipeline del EPUB fluido (tarea 15; §5.21 de design.md)."""

from __future__ import annotations

import re

import pymupdf
import pytest

from epub_asserts import (
    assert_epub_structure,
    body_text,
    nav_links,
    open_epub,
    opf_items,
    opf_spine,
)
from pdf2epub import metadata, pdfinfo
from pdf2epub.errors import Pdf2EpubError
from pdf2epub.options import Options
from pdf2epub.progress import Progress
from pdf2epub.reflow.pipeline import convert_reflow
from pdf_factory import PARAGRAPH, make_jpeg, make_text_pdf


def _options(**overrides: object) -> Options:
    base: dict[str, object] = {
        "box_width": 600,
        "box_height": 800,
        "jobs": 1,
        "max_part_bytes": 0,
    }
    base.update(overrides)
    return Options(**base)  # type: ignore[arg-type]


def _meta_for(pdf_path, options: Options):
    """Construye los metadatos reales de un PDF sintético, como lo haría la CLI."""
    doc = pdfinfo.open_pdf(pdf_path)
    try:
        sample = pdfinfo.sample_text(doc, [0])
        return metadata.build_meta(pdf_path, doc.metadata or {}, options, sample)
    finally:
        doc.close()


def test_convert_reflow_text_pdf_with_figure(tmp_path):
    pdf_path = tmp_path / "libro.pdf"
    make_text_pdf(pdf_path, with_figure=True)
    options = _options()
    meta = _meta_for(pdf_path, options)
    out_path = tmp_path / "out" / "libro.epub"

    result = convert_reflow(pdf_path, out_path, options, meta, Progress(enabled=False))

    assert result == [out_path]
    view = open_epub(out_path)
    assert_epub_structure(view)

    links = nav_links(view)
    chapters = [(d, h, t) for d, h, t in links if d == 1]
    assert [t for _, _, t in chapters] == ["Capítulo 1", "Capítulo 2", "Capítulo 3"]
    for c in range(1, 4):
        children = [t for d, _, t in links if d == 2 and t.startswith(f"Sección {c}.")]
        assert children == [f"Sección {c}.1", f"Sección {c}.2"]

    text = body_text(view)
    assert "MI LIBRO DE PRUEBA" not in text

    normalized_paragraph = " ".join(PARAGRAPH.split())
    p_texts = []
    for name in view.names:
        if name.startswith("OEBPS/text/c") and name.endswith(".xhtml"):
            root = view.xml(name)
            xhtml_ns = "{http://www.w3.org/1999/xhtml}"
            for p in root.iter(f"{xhtml_ns}p"):
                classes = p.attrib.get("class", "")
                if classes:
                    continue
                normalized = " ".join("".join(p.itertext()).split())
                p_texts.append(normalized)
    matching = [t for t in p_texts if t == normalized_paragraph]
    assert len(matching) == 12

    figure_found = False
    for name in view.names:
        if name.startswith("OEBPS/text/c") and name.endswith(".xhtml"):
            root = view.xml(name)
            xhtml_ns = "{http://www.w3.org/1999/xhtml}"
            for figure in root.iter(f"{xhtml_ns}figure"):
                figcaption = figure.find(f"{xhtml_ns}figcaption")
                if figcaption is None:
                    continue
                assert "".join(figcaption.itertext()) == "Figura 1: prueba"
                em = figcaption.find(f"{xhtml_ns}em")
                assert em is not None
                figure_found = True
    assert figure_found

    items = {itemref["idref"] for itemref in opf_spine(view)}
    first_idref = opf_spine(view)[0]["idref"]
    assert first_idref == "cover"
    assert "cover" in items


def test_convert_reflow_with_outline(tmp_path):
    pdf_path = tmp_path / "libro.pdf"
    make_text_pdf(pdf_path, outline=True)
    options = _options()
    meta = _meta_for(pdf_path, options)
    out_path = tmp_path / "out" / "libro.epub"

    result = convert_reflow(pdf_path, out_path, options, meta, Progress(enabled=False))

    view = open_epub(result[0])
    assert_epub_structure(view)
    links = nav_links(view)
    chapters = [(d, h, t) for d, h, t in links if d == 1]
    assert [t for _, _, t in chapters] == ["Capítulo 1", "Capítulo 2", "Capítulo 3"]
    for c in range(1, 4):
        children = [t for d, _, t in links if d == 2 and t.startswith(f"Sección {c}.")]
        assert children == [f"Sección {c}.1", f"Sección {c}.2"]


def test_convert_reflow_with_outline_distinct_titles(tmp_path):
    """Los capítulos salen de los marcadores aunque sus títulos no coincidan con el texto."""
    base_path = tmp_path / "base.pdf"
    make_text_pdf(base_path, outline=True)
    doc = pymupdf.open(base_path)
    toc = doc.get_toc(simple=True)
    doc.set_toc([[lvl, f"Parte {chr(64 + k)}", page] for k, (lvl, _t, page) in enumerate(toc, 1)])
    pdf_path = tmp_path / "libro.pdf"
    doc.save(pdf_path)
    doc.close()

    options = _options()
    meta = _meta_for(pdf_path, options)
    result = convert_reflow(
        pdf_path, tmp_path / "out" / "libro.epub", options, meta, Progress(enabled=False)
    )

    links = nav_links(open_epub(result[0]))
    assert [t for d, _, t in links if d == 1] == ["Parte A", "Parte B", "Parte C"]
    # Los títulos "Capítulo N" del texto se conservan como nivel 2 y son los hijos del índice.
    assert [t for d, _, t in links if d == 2] == ["Capítulo 1", "Capítulo 2", "Capítulo 3"]


def test_convert_reflow_imagen_compartida_una_sola_vez(tmp_path):
    """Una imagen idéntica en 2 páginas (no decorativa) se declara una vez en el manifiesto."""
    pdf_path = tmp_path / "compartida.pdf"
    jpeg = make_jpeg(600, 300, (200, 60, 30), noise_seed=11)
    doc = pymupdf.open()
    for n in range(2):
        page = doc.new_page(width=420, height=595)
        page.insert_text((40, 60), f"Capítulo {n + 1}", fontsize=22, fontname="hebo")
        page.insert_image(pymupdf.Rect(40, 90, 380, 260), stream=jpeg)
        rc = page.insert_textbox(
            pymupdf.Rect(40, 290, 380, 400), PARAGRAPH, fontsize=10, fontname="tiro"
        )
        assert rc >= 0
    doc.save(pdf_path)
    doc.close()

    options = _options()
    meta = _meta_for(pdf_path, options)
    result = convert_reflow(
        pdf_path, tmp_path / "out" / "compartida.epub", options, meta, Progress(enabled=False)
    )

    view = open_epub(result[0])
    assert_epub_structure(view)
    figure_items = [
        item
        for item in opf_items(view).values()
        if item["href"].startswith("images/") and item["href"] != "images/cover.jpg"
    ]
    assert len(figure_items) == 1
    srcs = re.findall(
        r'<img src="\.\./images/([^"]+)"',
        "".join(view.text(n) for n in view.names if re.match(r"OEBPS/text/c\d", n)),
    )
    assert len(srcs) == 2
    assert srcs[0] == srcs[1] == figure_items[0]["href"].removeprefix("images/")


def test_convert_reflow_sin_texto_lanza_error(tmp_path):
    pdf_path = tmp_path / "vectorial.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=400)
    page.draw_rect(pymupdf.Rect(50, 50, 350, 350), fill=(0, 0, 0))
    doc.save(pdf_path)
    doc.close()

    options = _options()
    meta = _meta_for(pdf_path, options)
    out_path = tmp_path / "out" / "vectorial.epub"

    with pytest.raises(Pdf2EpubError, match="--layout fixed"):
        convert_reflow(pdf_path, out_path, options, meta, Progress(enabled=False))


@pytest.mark.epubcheck
def test_convert_reflow_epubcheck(tmp_path, epubcheck):
    pdf_path = tmp_path / "libro.pdf"
    make_text_pdf(pdf_path, with_figure=True)
    options = _options()
    meta = _meta_for(pdf_path, options)
    out_path = tmp_path / "out" / "libro.epub"

    result = convert_reflow(pdf_path, out_path, options, meta, Progress(enabled=False))

    check = epubcheck(result[0])
    assert check.ok and check.warnings == 0, check.messages
