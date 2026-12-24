"""Fábrica de PDFs de prueba: construye PDFs sintéticos y deterministas.

Se usan en las pruebas de pdf2epub en lugar de los PDFs reales de ``Halo/``.
Todos los constructores reciben la ruta de destino, guardan el PDF (o la
imagen, en el caso de ``make_jpeg``) y devuelven esa misma ruta, salvo
``make_jpeg``, que devuelve los bytes del JPEG.
"""

from __future__ import annotations

import io
import random
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw

PARAGRAPH = (
    "La conversión de documentos requiere reconstruir párrafos completos a partir de "
    "líneas sueltas. Cada línea del PDF termina donde la maquetación lo decidió, no "
    "donde termina la idea. "
) * 3

# Alturas (en puntos) reservadas para cada tipo de elemento en make_text_pdf.
_CHAPTER_TITLE_HEIGHT = 50.0
_SECTION_TITLE_HEIGHT = 30.0
_PARAGRAPH_HEIGHT = 125.0
_PARAGRAPH_TWO_COL_HEIGHT = 245.0
_FIGURE_HEIGHT = 195.0
_PAGE_TOP = 60.0
_PAGE_BOTTOM_LIMIT = 545.0


def make_jpeg(
    width: int,
    height: int,
    color: tuple[int, int, int],
    label: str = "",
    noise_seed: int | None = None,
) -> bytes:
    """Genera una imagen JPEG RGB de color sólido, opcionalmente con texto o ruido."""
    img = Image.new("RGB", (width, height), color)
    if label:
        draw = ImageDraw.Draw(img)
        draw.text((10, 10), label, fill=(255, 255, 255))
    if noise_seed is not None:
        rnd = random.Random(noise_seed)
        pixels = img.load()
        for _ in range(2000):
            x = rnd.randrange(width)
            y = rnd.randrange(height)
            pixels[x, y] = (rnd.randrange(256), rnd.randrange(256), rnd.randrange(256))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def make_comic_pdf(
    path: Path,
    n_pages: int = 6,
    *,
    page_size: tuple[float, float] = (477, 734),
    with_text: bool = True,
    landscape_pages: tuple[int, ...] = (),
    outline: bool = False,
) -> Path:
    """Crea un PDF sintético de cómic: una imagen a página completa por página."""
    doc = pymupdf.open()
    for i in range(n_pages):
        size = (2 * page_size[0], page_size[1]) if i in landscape_pages else page_size
        page = doc.new_page(width=size[0], height=size[1])
        jpeg = make_jpeg(954, 1468, ((40 * i) % 256, 80, 160), f"P{i + 1}", noise_seed=i)
        page.insert_image(page.rect, stream=jpeg)
        if with_text:
            page.insert_text((40, 60), f"GLOBO {i + 1}", fontsize=18, fontname="hebo")
    if outline:
        if n_pages < 4:
            raise ValueError("outline=True exige n_pages >= 4")
        doc.set_toc([[1, "Capítulo 1", 1], [1, "Capítulo 2", 3], [2, "Escena", 4]])
    doc.save(path)
    doc.close()
    return path


def _new_page_if_needed(
    doc: pymupdf.Document, page: pymupdf.Page | None, y: float, needed: float, header_text: str
) -> tuple[pymupdf.Page, float]:
    """Pasa a página nueva si el siguiente elemento (de altura ``needed``) no cabe."""
    if page is not None and y + needed <= _PAGE_BOTTOM_LIMIT:
        return page, y
    new_page = doc.new_page(width=420, height=595)
    new_page.insert_text((40, 30), header_text, fontsize=8, fontname="helv")
    new_page.insert_text((360, 575), str(doc.page_count), fontsize=8, fontname="helv")
    return new_page, _PAGE_TOP


def make_text_pdf(
    path: Path,
    *,
    chapters: int = 3,
    sections_per_chapter: int = 2,
    outline: bool = False,
    two_columns: bool = False,
    with_figure: bool = False,
    header_text: str = "MI LIBRO DE PRUEBA",
) -> Path:
    """Crea un PDF sintético de texto corrido, con capítulos y secciones."""
    doc = pymupdf.open()
    page: pymupdf.Page | None = None
    y = 0.0
    toc: list[list[int | str]] = []
    paragraph_height = _PARAGRAPH_TWO_COL_HEIGHT if two_columns else _PARAGRAPH_HEIGHT

    for c in range(1, chapters + 1):
        page, _ = _new_page_if_needed(doc, None, 10**9, 0, header_text)
        y = _PAGE_TOP
        y += 20
        page.insert_text((40, y), f"Capítulo {c}", fontsize=22, fontname="hebo")
        toc.append([1, f"Capítulo {c}", doc.page_count])
        y += _CHAPTER_TITLE_HEIGHT - 20

        if with_figure and c == 1:
            jpeg = make_jpeg(600, 300, (20, 120, 200), noise_seed=7)
            page.insert_image(pymupdf.Rect(40, y, 380, y + 170), stream=jpeg)
            y += 175
            page.insert_text((40, y + 8), "Figura 1: prueba", fontsize=8, fontname="tiit")
            y += 20

        for s in range(1, sections_per_chapter + 1):
            page, y = _new_page_if_needed(doc, page, y, _SECTION_TITLE_HEIGHT, header_text)
            y += 10
            page.insert_text((40, y), f"Sección {c}.{s}", fontsize=14, fontname="hebo")
            y += _SECTION_TITLE_HEIGHT - 10

            for _p in range(2):
                page, y = _new_page_if_needed(doc, page, y, paragraph_height, header_text)
                if two_columns:
                    rc1 = page.insert_textbox(
                        pymupdf.Rect(40, y, 200, y + 230),
                        PARAGRAPH,
                        fontsize=10,
                        fontname="tiro",
                        align=pymupdf.TEXT_ALIGN_JUSTIFY,
                    )
                    rc2 = page.insert_textbox(
                        pymupdf.Rect(220, y, 380, y + 230),
                        PARAGRAPH,
                        fontsize=10,
                        fontname="tiro",
                        align=pymupdf.TEXT_ALIGN_JUSTIFY,
                    )
                    assert rc1 >= 0
                    assert rc2 >= 0
                else:
                    rc = page.insert_textbox(
                        pymupdf.Rect(40, y, 380, y + 110),
                        PARAGRAPH,
                        fontsize=10,
                        fontname="tiro",
                        align=pymupdf.TEXT_ALIGN_JUSTIFY,
                    )
                    assert rc >= 0
                y += paragraph_height

    if outline:
        doc.set_toc(toc)
    doc.save(path)
    doc.close()
    return path


def make_hyphenated_pdf(path: Path) -> Path:
    """Crea un PDF con un párrafo partido por guiones de división de palabra."""
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=595)
    lines = [
        "Este documento explica la conver-",
        "sión de archivos PDF a libros elec-",
        "trónicos. Fin del párrafo.",
    ]
    y = 100.0
    for line in lines:
        page.insert_text((40, y), line, fontsize=11, fontname="tiro")
        y += 14
    doc.save(path)
    doc.close()
    return path


def make_encrypted_pdf(path: Path) -> Path:
    """Crea un PDF de una página protegido con contraseña."""
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=595)
    page.insert_text((40, 40), "Contenido protegido", fontsize=12, fontname="helv")
    doc.save(
        path,
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="dueno",
        user_pw="secreto",
    )
    doc.close()
    return path


def make_broken_pdf(path: Path) -> Path:
    """Crea un archivo con extensión .pdf que no es un PDF válido."""
    path.write_bytes(b"%PDF-1.7\nesto no es un pdf\n")
    return path
