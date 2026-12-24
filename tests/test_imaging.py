"""Pruebas de pdf2epub.imaging (tarea 7, §5.7 de design.md)."""

from __future__ import annotations

import io
from pathlib import Path

import pymupdf
import pytest
from PIL import Image

from pdf2epub.imaging import render_clip, render_page
from pdf_factory import make_comic_pdf


@pytest.fixture
def comic_page(tmp_path: Path) -> pymupdf.Page:
    """Primera página de un cómic sintético de 477×734 pt."""
    pdf_path = make_comic_pdf(tmp_path / "comic.pdf", n_pages=1)
    doc = pymupdf.open(pdf_path, filetype="pdf")
    page = doc[0]
    yield page
    doc.close()


def test_render_page_fits_in_box_and_matches_height(comic_page: pymupdf.Page) -> None:
    result = render_page(comic_page, 1264, 1680)
    assert result.width <= 1264
    assert result.height <= 1680
    assert abs(result.height - 1680) <= 1


def test_render_page_jpeg_bytes_and_rgb_mode(comic_page: pymupdf.Page) -> None:
    result = render_page(comic_page, 1264, 1680)
    assert result.data[:2] == b"\xff\xd8"
    img = Image.open(io.BytesIO(result.data))
    assert img.mode == "RGB"


def test_render_page_grayscale_mode(comic_page: pymupdf.Page) -> None:
    result = render_page(comic_page, 1264, 1680, grayscale=True)
    img = Image.open(io.BytesIO(result.data))
    assert img.mode == "L"


def test_render_page_quality_affects_size(comic_page: pymupdf.Page) -> None:
    low = render_page(comic_page, 1264, 1680, quality=40)
    high = render_page(comic_page, 1264, 1680, quality=95)
    assert len(low.data) < len(high.data)


def test_render_page_horizontal_box_limits_by_height(comic_page: pymupdf.Page) -> None:
    result = render_page(comic_page, 1680, 400)
    assert abs(result.height - 400) <= 1


def test_render_clip_basic(comic_page: pymupdf.Page) -> None:
    result = render_clip(comic_page, pymupdf.Rect(0, 0, 100, 50), 200)
    assert result is not None
    assert abs(result.width - 200) <= 1
    assert abs(result.height - 100) <= 1


def test_render_clip_outside_page_is_none(comic_page: pymupdf.Page) -> None:
    far_outside = pymupdf.Rect(10_000, 10_000, 10_100, 10_050)
    assert render_clip(comic_page, far_outside, 200) is None


def test_render_clip_too_narrow_is_none(comic_page: pymupdf.Page) -> None:
    narrow = pymupdf.Rect(0, 0, 0.5, 50)
    assert render_clip(comic_page, narrow, 200) is None


def test_render_clip_respects_max_dpi(comic_page: pymupdf.Page) -> None:
    result = render_clip(comic_page, pymupdf.Rect(0, 0, 10, 10), 2000)
    assert result is not None
    assert result.width <= 42
    assert result.height <= 42


def test_render_clip_never_exceeds_max_side(comic_page: pymupdf.Page) -> None:
    """MuPDF redondea el recorte hacia fuera; el lado mayor no debe pasar de max_side (R4.6)."""
    for k in range(40):
        clip = pymupdf.Rect(10.3 + k * 0.37, 20.7, 350.1 + k * 0.53, 190.9)
        result = render_clip(comic_page, clip, 1264)
        assert result is not None
        assert max(result.width, result.height) <= 1264, (k, result.width, result.height)
        assert max(result.width, result.height) >= 1262
