"""Opciones de conversión y utilidades para interpretarlas (§5.2 de design.md)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PROFILES: dict[str, tuple[int, int]] = {
    "kindle-basic": (1072, 1448),  # Kindle básico
    "kindle-pw": (1264, 1680),  # Paperwhite 12.ª y 13.ª gen. y Colorsoft (Kindle del usuario)
    "kindle-scribe": (1860, 2480),  # Scribe
    "tablet": (1600, 2560),  # tabletas y PC
}
DEFAULT_PROFILE = "kindle-pw"
DEFAULT_QUALITY = 85
DEFAULT_MAX_PART_MB = 200
DEFAULT_JOBS = max(1, min(6, (os.cpu_count() or 2) - 1))

LayoutChoice = Literal["auto", "fixed", "reflow"]

_SIZE_RE = re.compile(r"^\s*(\d+)\s*[xX]\s*(\d+)\s*$")
_SIZE_MIN = 200
_SIZE_MAX = 6000

_NUMBER_RE = re.compile(r"^\d+$")
_RANGE_RE = re.compile(r"^(\d*)-(\d*)$")


@dataclass(frozen=True)
class Options:
    """Opciones de conversión resueltas a partir de la línea de órdenes."""

    layout: LayoutChoice = "auto"
    box_width: int = 1264
    box_height: int = 1680
    jpeg_quality: int = DEFAULT_QUALITY
    grayscale: bool = False
    max_part_bytes: int = DEFAULT_MAX_PART_MB * 1_000_000  # 0 = no dividir
    pages_spec: str | None = None
    title: str | None = None
    authors: tuple[str, ...] = ()
    language: str | None = None
    output_dir: Path | None = None
    overwrite: bool = False
    recursive: bool = False
    jobs: int = DEFAULT_JOBS
    validate: bool = True
    inspect: bool = False
    verbose: bool = False

    @property
    def reflow_image_max_side(self) -> int:
        """Lado mayor máximo de las imágenes del modo fluido."""
        return self.box_width


def parse_size(text: str) -> tuple[int, int]:
    """Interpreta un tamaño "ANCHOxALTO" (p. ej. "1264x1680").

    Acepta "x" o "X" y espacios alrededor. Cada lado debe estar entre 200 y
    6000. Lanza ``ValueError`` si el texto no tiene ese formato o algún lado
    queda fuera de rango.
    """
    match = _SIZE_RE.match(text)
    if match:
        width, height = int(match.group(1)), int(match.group(2))
        if _SIZE_MIN <= width <= _SIZE_MAX and _SIZE_MIN <= height <= _SIZE_MAX:
            return width, height
    raise ValueError(f"Tamaño inválido: '{text}'. Usa ANCHOxALTO, por ejemplo 1264x1680.")


def _parse_page_item(item: str, page_count: int) -> tuple[int, int]:
    """Interpreta un elemento de la lista de páginas y devuelve (inicio, fin), en 1..page_count."""
    if _NUMBER_RE.match(item):
        n = int(item)
        start, end, explicit_end = n, n, True
    else:
        match = _RANGE_RE.match(item)
        if not match or (match.group(1) == "" and match.group(2) == ""):
            raise ValueError(f"'{item}' no es un rango de páginas válido.")
        start_s, end_s = match.groups()
        start = int(start_s) if start_s else 1
        explicit_end = bool(end_s)
        end = int(end_s) if end_s else page_count

    if start < 1:
        raise ValueError(f"'{item}' no es válido: la página inicial debe ser al menos 1.")
    if start > page_count:
        raise ValueError(f"'{item}' no es válido: el PDF solo tiene {page_count} páginas.")
    if explicit_end and start > end:
        raise ValueError(f"'{item}' no es válido: la página inicial es mayor que la final.")
    end = min(end, page_count)
    return start, end


def resolve_pages(spec: str | None, page_count: int) -> list[int]:
    """Resuelve una especificación de páginas en una lista de índices desde 0.

    ``spec`` es ``None`` (todas las páginas) o una lista separada por comas de
    elementos ``N``, ``N-M``, ``N-`` o ``-M``, en numeración desde 1 e
    inclusivos. Lanza ``ValueError`` (con el elemento problemático en el
    mensaje) si algún elemento está mal formado o fuera de rango, si la
    especificación está vacía o si el resultado queda vacío.
    """
    if spec is None:
        return list(range(page_count))

    text = spec.replace(" ", "")
    if text == "":
        raise ValueError(f"La lista de páginas '{spec}' está vacía.")

    indices: set[int] = set()
    for item in text.split(","):
        start, end = _parse_page_item(item, page_count)
        indices.update(range(start - 1, end))

    if not indices:
        raise ValueError(f"La lista de páginas '{spec}' no selecciona ninguna página.")
    return sorted(indices)
