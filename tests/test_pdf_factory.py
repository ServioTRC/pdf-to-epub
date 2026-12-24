"""Pruebas de la fábrica de PDFs y de las utilidades para inspeccionar EPUB."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pymupdf
import pytest

from epub_asserts import assert_epub_structure, open_epub
from pdf_factory import (
    make_broken_pdf,
    make_comic_pdf,
    make_encrypted_pdf,
    make_hyphenated_pdf,
    make_text_pdf,
)

CONTAINER_XML = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles>
<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
</rootfiles>
</container>
"""

CONTENT_OPF = """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" \
xml:lang="es">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="bookid">urn:uuid:prueba</dc:identifier>
<dc:title>Prueba</dc:title>
<dc:language>es</dc:language>
</metadata>
<manifest>
<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
<item id="c1" href="text/c1.xhtml" media-type="application/xhtml+xml"/>
</manifest>
<spine toc="ncx">
<itemref idref="c1"/>
</spine>
</package>
"""

NAV_XHTML = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>Prueba</title></head>
<body>
<nav epub:type="toc" id="toc"><ol><li><a href="text/c1.xhtml">Capítulo 1</a></li></ol></nav>
</body>
</html>
"""

TOC_NCX = """<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" xml:lang="es">
<head><meta name="dtb:uid" content="urn:uuid:prueba"/></head>
<docTitle><text>Prueba</text></docTitle>
<navMap>
<navPoint id="np-1" playOrder="1"><navLabel><text>Capítulo 1</text></navLabel>
<content src="text/c1.xhtml"/></navPoint>
</navMap>
</ncx>
"""

C1_XHTML = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Capítulo 1</title></head>
<body><p>Hola</p></body></html>
"""


def _build_minimal_epub(path: Path, *, mimetype_first: bool = True) -> Path:
    """Construye a mano un EPUB mínimo, sin pasar por el escritor real."""
    entries: list[tuple[str, bytes, int]] = [
        ("mimetype", b"application/epub+zip", zipfile.ZIP_STORED),
        ("META-INF/container.xml", CONTAINER_XML.encode(), zipfile.ZIP_DEFLATED),
        ("OEBPS/content.opf", CONTENT_OPF.encode(), zipfile.ZIP_DEFLATED),
        ("OEBPS/nav.xhtml", NAV_XHTML.encode(), zipfile.ZIP_DEFLATED),
        ("OEBPS/toc.ncx", TOC_NCX.encode(), zipfile.ZIP_DEFLATED),
        ("OEBPS/text/c1.xhtml", C1_XHTML.encode(), zipfile.ZIP_DEFLATED),
    ]
    if not mimetype_first:
        entries[0], entries[1] = entries[1], entries[0]
    with zipfile.ZipFile(path, "w") as zf:
        for name, data, compress_type in entries:
            zf.writestr(zipfile.ZipInfo(name), data, compress_type=compress_type)
    return path


# --- make_comic_pdf -----------------------------------------------------------------


def test_make_comic_pdf_basic(tmp_path: Path) -> None:
    path = make_comic_pdf(tmp_path / "comic.pdf", n_pages=6)
    doc = pymupdf.open(path)
    try:
        assert doc.page_count == 6
        for page in doc:
            assert page.rect.width == pytest.approx(477)
            assert page.rect.height == pytest.approx(734)
            infos = page.get_image_info()
            assert infos
            bbox = pymupdf.Rect(infos[0]["bbox"])
            assert bbox == page.rect
        assert "GLOBO 1" in doc[0].get_text()
    finally:
        doc.close()


def test_make_comic_pdf_landscape_and_outline(tmp_path: Path) -> None:
    path = make_comic_pdf(
        tmp_path / "comic_land.pdf", n_pages=6, landscape_pages=(2,), outline=True
    )
    doc = pymupdf.open(path)
    try:
        page3 = doc[2]
        assert page3.rect.width == pytest.approx(954)
        assert page3.rect.height == pytest.approx(734)
        toc = doc.get_toc()
        assert len(toc) == 3
    finally:
        doc.close()


# --- make_text_pdf --------------------------------------------------------------


def test_make_text_pdf_basic(tmp_path: Path) -> None:
    path = make_text_pdf(tmp_path / "libro.pdf")
    doc = pymupdf.open(path)
    try:
        assert doc.page_count > 1
        full_text = "".join(page.get_text() for page in doc)
        assert "Capítulo 1" in full_text
        assert "Sección 3.2" in full_text
        assert "MI LIBRO DE PRUEBA" in full_text
        for page in doc:
            assert page.get_image_info() == []
    finally:
        doc.close()


def test_make_text_pdf_with_figure_two_columns_outline(tmp_path: Path) -> None:
    path = make_text_pdf(
        tmp_path / "libro_completo.pdf",
        with_figure=True,
        two_columns=True,
        outline=True,
    )
    doc = pymupdf.open(path)
    try:
        total_images = sum(len(page.get_image_info()) for page in doc)
        assert total_images == 1
        toc = doc.get_toc()
        assert len(toc) == 3
    finally:
        doc.close()


# --- make_hyphenated_pdf, make_encrypted_pdf, make_broken_pdf -------------------------


def test_make_hyphenated_pdf(tmp_path: Path) -> None:
    path = make_hyphenated_pdf(tmp_path / "guion.pdf")
    doc = pymupdf.open(path)
    try:
        assert "conver-" in doc[0].get_text()
    finally:
        doc.close()


def test_make_encrypted_pdf(tmp_path: Path) -> None:
    path = make_encrypted_pdf(tmp_path / "cifrado.pdf")
    doc = pymupdf.open(path)
    try:
        assert doc.needs_pass
    finally:
        doc.close()


def test_make_broken_pdf(tmp_path: Path) -> None:
    path = make_broken_pdf(tmp_path / "roto.pdf")
    with pytest.raises(pymupdf.FileDataError):
        pymupdf.open(path, filetype="pdf")


# --- epub_asserts ----------------------------------------------------------------


def test_assert_epub_structure_passes_on_minimal_epub(tmp_path: Path) -> None:
    path = _build_minimal_epub(tmp_path / "minimo.epub")
    view = open_epub(path)
    assert_epub_structure(view)


def test_assert_epub_structure_fails_if_mimetype_not_first(tmp_path: Path) -> None:
    path = _build_minimal_epub(tmp_path / "malo.epub", mimetype_first=False)
    view = open_epub(path)
    with pytest.raises(AssertionError):
        assert_epub_structure(view)
