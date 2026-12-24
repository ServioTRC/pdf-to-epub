"""Renderizado de páginas y recortes de PDF a imágenes JPEG (§5.7 de design.md)."""

from __future__ import annotations

import io
from dataclasses import dataclass

import pymupdf
from PIL import Image


@dataclass(frozen=True)
class RenderedImage:
    """Imagen JPEG renderizada, con sus dimensiones en píxeles."""

    data: bytes  # JPEG
    width: int
    height: int


def encode_jpeg(pix: pymupdf.Pixmap, quality: int) -> bytes:
    """Codifica un ``Pixmap`` de PyMuPDF como JPEG con Pillow."""
    if pix.n == 1:
        mode = "L"
    elif pix.n == 3:
        mode = "RGB"
    else:
        raise ValueError(f"Pixmap con {pix.n} canales no soportado; se esperaba 1 (L) o 3 (RGB).")
    img = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True, progressive=False)
    return buf.getvalue()


def render_page(
    page: pymupdf.Page,
    box_w: int,
    box_h: int,
    *,
    grayscale: bool = False,
    quality: int = 85,
) -> RenderedImage:
    """Renderiza una página completa ajustada a una caja de ``box_w`` × ``box_h`` píxeles."""
    if page.rect.width == 0 or page.rect.height == 0:
        raise ValueError("La página tiene ancho o alto 0.")
    scale = min(box_w / page.rect.width, box_h / page.rect.height)
    colorspace = pymupdf.csGRAY if grayscale else pymupdf.csRGB
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=colorspace, alpha=False)
    data = encode_jpeg(pix, quality)
    return RenderedImage(data=data, width=pix.width, height=pix.height)


def render_clip(
    page: pymupdf.Page,
    clip: pymupdf.Rect,
    max_side: int,
    *,
    grayscale: bool = False,
    quality: int = 85,
    max_dpi: int = 300,
) -> RenderedImage | None:
    """Renderiza un recorte de página, limitado por ``max_side`` px y ``max_dpi``."""
    clip = clip & page.rect
    if clip.width < 1 or clip.height < 1:
        return None
    zoom = min(max_side / max(clip.width, clip.height), max_dpi / 72)
    colorspace = pymupdf.csGRAY if grayscale else pymupdf.csRGB
    pix = page.get_pixmap(
        matrix=pymupdf.Matrix(zoom, zoom), clip=clip, colorspace=colorspace, alpha=False
    )
    # MuPDF redondea los bordes del recorte hacia fuera y puede pasarse 1 px de `max_side`.
    for _ in range(3):
        longest = max(pix.width, pix.height)
        if longest <= max_side:
            break
        zoom *= (max_side - 0.5) / longest
        pix = page.get_pixmap(
            matrix=pymupdf.Matrix(zoom, zoom), clip=clip, colorspace=colorspace, alpha=False
        )
    if pix.width < 2 or pix.height < 2:
        return None
    data = encode_jpeg(pix, quality)
    return RenderedImage(data=data, width=pix.width, height=pix.height)
