"""Representación intermedia (IR) del modo fluido.

Estas estructuras guardan el contenido de un PDF ya normalizado (párrafos,
títulos, figuras, tablas...) antes de convertirlo a XHTML. Las produce
``reflow/extract.py`` y las transforma ``reflow/structure.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

BlockKind = Literal[
    "paragraph", "heading", "label", "list_item", "caption", "note", "figure", "table"
]


@dataclass
class Run:
    """Fragmento de texto con un estilo uniforme (negrita, cursiva)."""

    text: str
    bold: bool = False
    italic: bool = False


@dataclass
class Line:
    """Línea de texto reconstruida a partir de los spans de PyMuPDF."""

    bbox: tuple[float, float, float, float]
    runs: list[Run]
    size: float  # tamaño de letra máximo de la línea
    baseline: float | None = None  # y de la línea base (origin del span más grande); §6.6


@dataclass
class Block:
    """Unidad de contenido de una página: párrafo, título, figura, tabla..."""

    kind: BlockKind
    page: int  # índice desde 0 en el PDF
    bbox: tuple[float, float, float, float]
    runs: list[Run] = field(default_factory=list)
    size: float = 0.0  # ver §5.18
    level: int = 0  # títulos: 1..4 (lo asigna structure)
    image: str | None = None  # figura: nombre de archivo, p. ej. "i0093_01.jpg"
    image_size: tuple[int, int] | None = None
    caption: list[Run] | None = None
    rows: list[list[str]] | None = None
    anchor: str | None = None  # títulos: "h0001"... (lo asigna structure)


@dataclass
class Chapter:
    """Capítulo del libro, con sus bloques ya ordenados."""

    title: str
    blocks: list[Block]
    generated_heading: bool  # True: render emite un <h1> con `title` al principio
    anchor: str | None = None
