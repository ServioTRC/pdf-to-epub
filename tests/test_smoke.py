"""Prueba mínima: el paquete y sus dependencias se importan."""

from __future__ import annotations


def test_version() -> None:
    import pdf2epub

    assert pdf2epub.__version__ == "0.1.0"


def test_dependencies_import() -> None:
    import pymupdf
    import pymupdf4llm

    assert pymupdf.__version__
    assert pymupdf4llm is not None
