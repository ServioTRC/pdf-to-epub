"""Utilidades para producir XML/XHTML válido a partir de texto arbitrario.

El texto de los PDF (títulos, autores, leyendas...) puede contener
caracteres que no son válidos en XML 1.0 o que hay que escapar antes de
insertarlos en un documento. Estas funciones se usan en toda la generación
de EPUB (§5.8 de design.md).
"""

from __future__ import annotations

import re

# Caracteres válidos en XML 1.0: \t \n \r, U+0020-U+D7FF, U+E000-U+FFFD y
# U+10000-U+10FFFF. Esta expresión captura todo lo que NO es válido.
_INVALID_XML_CHARS_RE = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def strip_invalid_xml_chars(text: str) -> str:
    """Elimina los caracteres no permitidos en XML 1.0."""
    return _INVALID_XML_CHARS_RE.sub("", text)


def escape_text(text: str) -> str:
    """Limpia y escapa texto para usarlo como contenido de un elemento XML."""
    cleaned = strip_invalid_xml_chars(text)
    cleaned = cleaned.replace("&", "&amp;")
    cleaned = cleaned.replace("<", "&lt;")
    cleaned = cleaned.replace(">", "&gt;")
    return cleaned


def escape_attr(text: str) -> str:
    """Limpia y escapa texto para usarlo como valor de un atributo XML."""
    cleaned = escape_text(text)
    cleaned = cleaned.replace('"', "&quot;")
    cleaned = cleaned.replace("'", "&#39;")
    return cleaned
