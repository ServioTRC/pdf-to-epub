"""Excepciones propias de pdf2epub.

Las excepciones de este módulo son errores esperados: su mensaje, en
español, se muestra al usuario sin traza (salvo que se pida lo contrario
con ``--verbose``).
"""

from __future__ import annotations


class Pdf2EpubError(Exception):
    """Error esperado; el mensaje (en español) se muestra al usuario sin traza."""


class InvalidPdfError(Pdf2EpubError):
    """El archivo no es un PDF válido o está dañado."""


class EncryptedPdfError(Pdf2EpubError):
    """El PDF está protegido con contraseña."""


class EmptyPdfError(Pdf2EpubError):
    """El PDF no tiene páginas."""
