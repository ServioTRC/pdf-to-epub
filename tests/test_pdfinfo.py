"""Pruebas de pdf2epub.pdfinfo (tarea 5)."""

from __future__ import annotations

from pathlib import Path

import pytest

from pdf2epub.errors import EncryptedPdfError, InvalidPdfError
from pdf2epub.pdfinfo import (
    DocStats,
    analyze,
    decide_layout,
    open_pdf,
    outline,
    sample_indices,
    sample_text,
)
from pdf_factory import (
    make_broken_pdf,
    make_comic_pdf,
    make_encrypted_pdf,
    make_text_pdf,
)

# --------------------------------------------------------------------------
# sample_indices
# --------------------------------------------------------------------------


def test_sample_indices_cero() -> None:
    assert sample_indices(0) == []


def test_sample_indices_menor_que_k() -> None:
    assert sample_indices(5) == [0, 1, 2, 3, 4]


def test_sample_indices_cien() -> None:
    result = sample_indices(100)
    assert len(result) == 40
    assert result == sorted(set(result))
    assert result[0] == 0
    assert result[-1] == 99


def test_sample_indices_cuarenta_y_uno_con_k_cuarenta() -> None:
    result = sample_indices(41, 40)
    assert len(result) == 40
    assert result[0] == 0
    assert result[-1] == 40


# --------------------------------------------------------------------------
# open_pdf
# --------------------------------------------------------------------------


def test_open_pdf_roto(tmp_path: Path) -> None:
    path = make_broken_pdf(tmp_path / "roto.pdf")
    with pytest.raises(InvalidPdfError, match="no es un PDF válido"):
        open_pdf(path)


def test_open_pdf_cifrado(tmp_path: Path) -> None:
    path = make_encrypted_pdf(tmp_path / "cifrado.pdf")
    with pytest.raises(EncryptedPdfError, match="contraseña"):
        open_pdf(path)


def test_open_pdf_texto_plano_con_extension_pdf(tmp_path: Path) -> None:
    path = tmp_path / "plano.pdf"
    path.write_text("Esto es texto plano disfrazado de PDF, no un PDF real.")
    with pytest.raises(InvalidPdfError):
        open_pdf(path)


# --------------------------------------------------------------------------
# analyze + decide_layout, con PDFs sintéticos
# --------------------------------------------------------------------------


def test_analyze_comic_da_fijo(tmp_path: Path) -> None:
    path = make_comic_pdf(tmp_path / "comic.pdf")
    doc = open_pdf(path)
    stats = analyze(doc)
    doc.close()
    assert stats.full_image_ratio == 1.0
    assert decide_layout(stats) == "fixed"


def test_analyze_texto_da_fluido(tmp_path: Path) -> None:
    path = make_text_pdf(tmp_path / "texto.pdf")
    doc = open_pdf(path)
    stats = analyze(doc)
    doc.close()
    assert stats.full_image_ratio == 0
    assert stats.median_text_density >= 12
    assert decide_layout(stats) == "reflow"


def test_analyze_texto_con_figura_da_fluido(tmp_path: Path) -> None:
    path = make_text_pdf(tmp_path / "texto_figura.pdf", with_figure=True)
    doc = open_pdf(path)
    stats = analyze(doc)
    doc.close()
    assert decide_layout(stats) == "reflow"


# --------------------------------------------------------------------------
# decide_layout con DocStats construidos a mano, uno por regla de §6.1
# --------------------------------------------------------------------------


def _stats(
    full_image_ratio: float, image_heavy_ratio: float, median_text_density: float
) -> DocStats:
    return DocStats(
        page_count=1,
        sampled=(),
        full_image_ratio=full_image_ratio,
        image_heavy_ratio=image_heavy_ratio,
        median_text_density=median_text_density,
        has_outline=False,
    )


@pytest.mark.parametrize(
    ("full_image_ratio", "image_heavy_ratio", "median_text_density", "expected"),
    [
        (0.6, 0.6, 0, "fixed"),  # regla 1: imagen a página completa
        (0.1, 0.2, 20, "reflow"),  # regla 2: densidad de texto alta
        (0.1, 0.8, 5, "fixed"),  # regla 3: imágenes grandes
        (0, 0, 0.5, "fixed"),  # regla 4: páginas vectoriales sin texto
        (0, 0, 5, "reflow"),  # por defecto
    ],
)
def test_decide_layout_reglas(
    full_image_ratio: float,
    image_heavy_ratio: float,
    median_text_density: float,
    expected: str,
) -> None:
    stats = _stats(full_image_ratio, image_heavy_ratio, median_text_density)
    assert decide_layout(stats) == expected


# --------------------------------------------------------------------------
# outline
# --------------------------------------------------------------------------


def test_outline_comic(tmp_path: Path) -> None:
    path = make_comic_pdf(tmp_path / "comic_outline.pdf", n_pages=6, outline=True)
    doc = open_pdf(path)
    entries = outline(doc)
    doc.close()
    assert entries == [
        (1, "Capítulo 1", 0),
        (1, "Capítulo 2", 2),
        (2, "Escena", 3),
    ]


# --------------------------------------------------------------------------
# sample_text
# --------------------------------------------------------------------------


def test_sample_text_recorta_a_max_chars(tmp_path: Path) -> None:
    path = make_text_pdf(tmp_path / "texto.pdf")
    doc = open_pdf(path)
    text = sample_text(doc, [0, 1], max_chars=50)
    doc.close()
    assert len(text) == 50


def test_sample_text_concatena_en_orden(tmp_path: Path) -> None:
    path = make_comic_pdf(tmp_path / "comic.pdf", n_pages=3)
    doc = open_pdf(path)
    text = sample_text(doc, [0, 1, 2])
    doc.close()
    assert "GLOBO 1" in text
    assert text.index("GLOBO 1") < text.index("GLOBO 2") < text.index("GLOBO 3")


# --------------------------------------------------------------------------
# page_stats / analyze: comprobaciones adicionales (no pedidas explícitamente,
# pero útiles para verificar la implementación de §5.5).
# --------------------------------------------------------------------------


def test_analyze_has_outline(tmp_path: Path) -> None:
    con_marcadores = make_comic_pdf(tmp_path / "con.pdf", n_pages=4, outline=True)
    sin_marcadores = make_comic_pdf(tmp_path / "sin.pdf", n_pages=4, outline=False)
    doc_con = open_pdf(con_marcadores)
    doc_sin = open_pdf(sin_marcadores)
    assert analyze(doc_con).has_outline is True
    assert analyze(doc_sin).has_outline is False
    doc_con.close()
    doc_sin.close()


def test_analyze_indices_explicitos(tmp_path: Path) -> None:
    path = make_comic_pdf(tmp_path / "comic.pdf", n_pages=6)
    doc = open_pdf(path)
    stats = analyze(doc, [0, 1])
    doc.close()
    assert len(stats.sampled) == 2
    assert stats.page_count == 6
