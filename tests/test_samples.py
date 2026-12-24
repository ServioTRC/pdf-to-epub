"""Pruebas con los PDFs reales de ``Halo/`` (tarea 16; §8 y §11 de design.md,
requirements.md R2.4 y R4.3).

Se omiten si no existe ``Halo/`` (no se versiona y no todos los entornos la
tienen). Solo leen esos PDFs: nunca los modifican y toda la salida de las
conversiones va a ``tmp_path``. Tardan varios minutos (las 17 muestras
ocupan unos 10 GB) y por eso llevan el marcador ``samples``, excluido por
defecto (ver ``addopts`` en ``pyproject.toml``).
"""

from __future__ import annotations

import io
import time

import pytest
from PIL import Image

from conftest import SAMPLES_DIR
from epub_asserts import XHTML_NS, body_text, nav_links, open_epub
from pdf2epub import metadata, pdfinfo
from pdf2epub.fixed.pipeline import convert_fixed
from pdf2epub.options import Options, resolve_pages
from pdf2epub.progress import Progress
from pdf2epub.reflow.pipeline import convert_reflow

pytestmark = pytest.mark.samples

if not SAMPLES_DIR.exists():
    pytest.skip("no existe Halo/: pruebas con muestras reales omitidas", allow_module_level=True)

# (archivo, modo esperado) de handoff.md §10.1: fluido solo para la enciclopedia.
SAMPLE_LAYOUTS = [
    ("halo_collateraldamage.pdf", "fixed"),
    ("halo_escalationvolume1.pdf", "fixed"),
    ("halo_escalationvolume3.pdf", "fixed"),
    ("halo_escalationvolume4.pdf", "fixed"),
    ("halo_fallofreach.pdf", "fixed"),
    ("halo_initiation.pdf", "fixed"),
    ("halo_legacycollection.pdf", "fixed"),
    ("halo_lonewolf.pdf", "fixed"),
    ("halo_riseofatriox.pdf", "fixed"),
    ("halo_talesfromslipspace.pdf", "fixed"),
    ("haloencyclopedia.pdf", "reflow"),
    ("haloescalationvolume2.pdf", "fixed"),
    ("halographicnovelnewedition.pdf", "fixed"),
    ("haloomnibusvolume1.pdf", "fixed"),
    ("haloomnibusvolume2.pdf", "fixed"),
    ("theartofhaloinfinite.pdf", "fixed"),
    ("themakingofhalotheserieshopeheroismhumanity.pdf", "fixed"),
]


def _meta_for(doc, pdf_path, options, indices):
    """Construye los metadatos reales de un PDF, igual que lo hace ``cli.py``."""
    sample_idx = [indices[i] for i in pdfinfo.sample_indices(len(indices))]
    sample = pdfinfo.sample_text(doc, sample_idx[:10])
    return metadata.build_meta(pdf_path, doc.metadata or {}, options, sample)


@pytest.mark.parametrize("filename, expected_layout", SAMPLE_LAYOUTS)
def test_decide_layout_muestras_reales(filename, expected_layout):
    """Con las 17 muestras, la regla de §6.1 debe elegir fluido solo para la enciclopedia (R2.4)."""
    pdf_path = SAMPLES_DIR / filename
    doc = pdfinfo.open_pdf(pdf_path)
    try:
        indices = list(range(doc.page_count))
        sample_idx = [indices[i] for i in pdfinfo.sample_indices(len(indices))]
        stats = pdfinfo.analyze(doc, sample_idx)
        layout = pdfinfo.decide_layout(stats)
    finally:
        doc.close()
    assert layout == expected_layout, filename


def test_convert_fixed_escalation_volume1_paginas_1_8(tmp_path):
    """8 páginas de un cómic real, con imágenes que caben en el perfil por defecto."""
    pdf_path = SAMPLES_DIR / "halo_escalationvolume1.pdf"
    options = Options(pages_spec="1-8")
    out_path = tmp_path / "escalation.epub"

    doc = pdfinfo.open_pdf(pdf_path)
    try:
        indices = resolve_pages(options.pages_spec, doc.page_count)
        meta = _meta_for(doc, pdf_path, options, indices)
    finally:
        doc.close()

    written = convert_fixed(pdf_path, out_path, options, meta, Progress(enabled=False))
    assert written == [out_path]

    view = open_epub(out_path)
    page_files = [n for n in view.names if n.startswith("OEBPS/text/p") and n.endswith(".xhtml")]
    assert len(page_files) == 8

    image_names = [n for n in view.names if n.startswith("OEBPS/images/") and n.endswith(".jpg")]
    assert image_names
    for name in image_names:
        img = Image.open(io.BytesIO(view.read(name)))
        assert img.width <= options.box_width + 1
        assert img.height <= options.box_height + 1


@pytest.mark.epubcheck
def test_convert_fixed_escalation_volume1_epubcheck(tmp_path, epubcheck):
    pdf_path = SAMPLES_DIR / "halo_escalationvolume1.pdf"
    options = Options(pages_spec="1-8")
    out_path = tmp_path / "escalation.epub"

    doc = pdfinfo.open_pdf(pdf_path)
    try:
        indices = resolve_pages(options.pages_spec, doc.page_count)
        meta = _meta_for(doc, pdf_path, options, indices)
    finally:
        doc.close()

    written = convert_fixed(pdf_path, out_path, options, meta, Progress(enabled=False))
    check = epubcheck(written[0])
    assert check.ok and check.warnings == 0, check.messages


def _convert_encyclopedia(tmp_path, pages_spec, out_name="enciclopedia.epub"):
    pdf_path = SAMPLES_DIR / "haloencyclopedia.pdf"
    options = Options(pages_spec=pages_spec)
    out_path = tmp_path / out_name

    doc = pdfinfo.open_pdf(pdf_path)
    try:
        indices = resolve_pages(options.pages_spec, doc.page_count)
        meta = _meta_for(doc, pdf_path, options, indices)
    finally:
        doc.close()

    written = convert_reflow(pdf_path, out_path, options, meta, Progress(enabled=False))
    return written[0]


def test_convert_reflow_enciclopedia_pagina_93(tmp_path):
    """La página 93 tiene una maquetación a 2 columnas con encabezados (R4.3)."""
    out_path = _convert_encyclopedia(tmp_path, "93")
    view = open_epub(out_path)

    headings_text = []
    for name in view.names:
        if name.startswith("OEBPS/text/c") and name.endswith(".xhtml"):
            root = view.xml(name)
            for tag in ("h1", "h2"):
                for heading in root.iter(f"{{{XHTML_NS}}}{tag}"):
                    headings_text.append("".join(heading.itertext()))

    assert any("BATTLE FOR EARTH" in t for t in headings_text), headings_text

    text = body_text(view)
    assert "T H E D E F I N I T I V E" not in text
    pos_a = text.find("Shortly after their return")
    pos_b = text.find("all who had left the Covenant")
    assert pos_a != -1 and pos_b != -1, text
    assert pos_a < pos_b


@pytest.mark.epubcheck
def test_convert_reflow_enciclopedia_pagina_93_epubcheck(tmp_path, epubcheck):
    out_path = _convert_encyclopedia(tmp_path, "93")
    check = epubcheck(out_path)
    assert check.ok and check.warnings == 0, check.messages


def test_convert_reflow_enciclopedia_89_130(tmp_path):
    """Un tramo de 42 páginas con varios capítulos; se informa el tiempo de conversión."""
    start = time.monotonic()
    out_path = _convert_encyclopedia(tmp_path, "89-130")
    elapsed = time.monotonic() - start
    print(f"\nConversión de haloencyclopedia.pdf, páginas 89-130: {elapsed:.1f} s")

    view = open_epub(out_path)
    chapters = [depth for depth, _href, _title in nav_links(view) if depth == 1]
    assert len(chapters) >= 2


@pytest.mark.epubcheck
def test_convert_reflow_enciclopedia_89_130_epubcheck(tmp_path, epubcheck):
    out_path = _convert_encyclopedia(tmp_path, "89-130")
    check = epubcheck(out_path)
    assert check.ok and check.warnings == 0, check.messages
