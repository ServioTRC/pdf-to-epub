"""Fixtures comunes de las pruebas."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def epubcheck():
    """Devuelve run_epubcheck o salta la prueba si no está disponible."""
    from pdf2epub.validate import epubcheck_available, run_epubcheck

    if not epubcheck_available():
        pytest.skip("epubcheck no disponible")
    return run_epubcheck


SAMPLES_DIR = Path(__file__).resolve().parents[1] / "Halo"
