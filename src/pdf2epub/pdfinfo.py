"""Análisis de PDFs y decisión del modo de conversión (§5.5 de design.md).

Este módulo resume las propiedades de un PDF (muestreando sus páginas) para
decidir si conviene convertirlo en modo fijo (cómics y libros de arte) o en
modo fluido (libros de texto). También expone utilidades auxiliares usadas
por el resto del programa: abrir el PDF con los errores propios de
pdf2epub, tomar texto de muestra y leer los marcadores del documento.
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pymupdf

from pdf2epub.errors import EmptyPdfError, EncryptedPdfError, InvalidPdfError

# Umbrales de la regla de decisión de modo (§6.1 de design.md), calibrados
# con las muestras de Halo/.
FULL_IMAGE_COVERAGE = 0.85
HEAVY_IMAGE_COVERAGE = 0.30
FULL_IMAGE_RATIO_FOR_FIXED = 0.5
TEXT_DENSITY_FOR_REFLOW = 12.0  # caracteres por pulgada cuadrada
HEAVY_RATIO_FOR_FIXED = 0.5
MIN_TEXT_DENSITY = 1.0
SAMPLE_SIZE = 40

# Puntos² por pulgada² (72² = 5184): convierte área en puntos a pulgadas².
_POINTS_PER_SQUARE_INCH = 5184.0


@dataclass(frozen=True)
class PageStats:
    """Estadísticas de una sola página, calculadas por ``page_stats``."""

    index: int  # índice desde 0 en el PDF
    width_pt: float
    height_pt: float
    text_chars: int  # len(page.get_text("text").strip())
    image_coverage: float  # 0..1: mayor fracción de la página cubierta por una sola imagen


@dataclass(frozen=True)
class DocStats:
    """Estadísticas del documento, calculadas sobre una muestra de páginas."""

    page_count: int
    sampled: tuple[PageStats, ...]
    full_image_ratio: float  # fracción de páginas con image_coverage >= 0.85
    image_heavy_ratio: float  # fracción de páginas con image_coverage >= 0.30
    median_text_density: float  # mediana de text_chars / (ancho_pt * alto_pt / 5184)
    has_outline: bool


def open_pdf(path: Path) -> pymupdf.Document:
    """Abre un PDF o lanza el error propio de pdf2epub que corresponda.

    Lanza ``InvalidPdfError`` si el archivo no es un PDF válido o está
    dañado, ``EncryptedPdfError`` si está protegido con contraseña y
    ``EmptyPdfError`` si no tiene páginas.
    """
    try:
        doc = pymupdf.open(path, filetype="pdf")
    except (pymupdf.FileDataError, pymupdf.EmptyFileError, RuntimeError) as exc:
        raise InvalidPdfError(f"'{path.name}' no es un PDF válido o está dañado.") from exc
    if doc.needs_pass:
        doc.close()
        raise EncryptedPdfError(f"'{path.name}' está protegido con contraseña.")
    if doc.page_count == 0:
        doc.close()
        raise EmptyPdfError(f"'{path.name}' no tiene páginas.")
    return doc


def sample_indices(count: int, k: int = SAMPLE_SIZE) -> list[int]:
    """Elige hasta ``k`` índices repartidos uniformemente entre 0 y ``count - 1``."""
    if count == 0:
        return []
    if count <= k:
        return list(range(count))
    return sorted({round(i * (count - 1) / (k - 1)) for i in range(k)})


def page_stats(page: pymupdf.Page) -> PageStats:
    """Calcula las estadísticas de una página (tamaño, texto y cobertura de imagen)."""
    rect = page.rect
    area = rect.width * rect.height
    coverage = 0.0
    if area > 0:
        for info in page.get_image_info():
            box = pymupdf.Rect(info["bbox"]) & rect
            width = max(0.0, box.x1 - box.x0)
            height = max(0.0, box.y1 - box.y0)
            cov = (width * height) / area
            if cov > coverage:
                coverage = cov
        coverage = min(coverage, 1.0)
    text_chars = len(page.get_text("text").strip())
    return PageStats(
        index=page.number,
        width_pt=rect.width,
        height_pt=rect.height,
        text_chars=text_chars,
        image_coverage=coverage,
    )


def analyze(doc: pymupdf.Document, indices: Sequence[int] | None = None) -> DocStats:
    """Analiza una muestra de páginas del documento (todas si ``indices`` es ``None``)."""
    if indices is None:
        indices = sample_indices(doc.page_count)
    sampled = tuple(page_stats(doc[i]) for i in indices)

    if sampled:
        full_image_ratio = sum(1 for p in sampled if p.image_coverage >= FULL_IMAGE_COVERAGE) / len(
            sampled
        )
        image_heavy_ratio = sum(
            1 for p in sampled if p.image_coverage >= HEAVY_IMAGE_COVERAGE
        ) / len(sampled)
        densities = [
            p.text_chars / (p.width_pt * p.height_pt / _POINTS_PER_SQUARE_INCH)
            if p.width_pt * p.height_pt > 0
            else 0.0
            for p in sampled
        ]
        median_text_density = statistics.median(densities)
    else:
        full_image_ratio = 0.0
        image_heavy_ratio = 0.0
        median_text_density = 0.0

    return DocStats(
        page_count=doc.page_count,
        sampled=sampled,
        full_image_ratio=full_image_ratio,
        image_heavy_ratio=image_heavy_ratio,
        median_text_density=median_text_density,
        has_outline=bool(doc.get_toc(simple=True)),
    )


def decide_layout(stats: DocStats) -> Literal["fixed", "reflow"]:
    """Decide el modo de conversión a partir de las estadísticas del documento (§6.1)."""
    if stats.full_image_ratio >= FULL_IMAGE_RATIO_FOR_FIXED:
        return "fixed"
    if stats.median_text_density >= TEXT_DENSITY_FOR_REFLOW:
        return "reflow"
    if stats.image_heavy_ratio >= HEAVY_RATIO_FOR_FIXED:
        return "fixed"
    if stats.median_text_density < MIN_TEXT_DENSITY:
        return "fixed"
    return "reflow"


def sample_text(doc: pymupdf.Document, indices: Sequence[int], max_chars: int = 20_000) -> str:
    """Concatena el texto de las páginas indicadas, hasta ``max_chars`` caracteres."""
    parts: list[str] = []
    total = 0
    for i in indices:
        text = doc[i].get_text("text")
        parts.append(text)
        total += len(text)
        if total > max_chars:
            break
    return "\n".join(parts)[:max_chars]


def outline(doc: pymupdf.Document) -> list[tuple[int, str, int]]:
    """Lee los marcadores del PDF como (nivel, título limpio, índice de página desde 0)."""
    page_count = doc.page_count
    result: list[tuple[int, str, int]] = []
    for level, title, page_num in doc.get_toc(simple=True):
        clean_title = " ".join(title.split())
        if not clean_title:
            continue
        if not (1 <= page_num <= page_count):
            continue
        result.append((level, clean_title, page_num - 1))
    return result
