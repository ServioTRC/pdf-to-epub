"""Estructuras de datos del paquete EPUB (§5.9 de design.md).

``EpubPackage`` reúne todo lo necesario para escribir un EPUB 3, tanto en
modo fijo como fluido. Lo construyen ``fixed/pipeline.py`` y
``reflow/pipeline.py``, y lo consume ``epub/writer.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class BookMeta:
    """Metadatos del libro completo (o de una parte, ver ``metadata.part_meta``)."""

    title: str
    authors: tuple[str, ...]
    language: str  # etiqueta BCP 47, p. ej. "es" o "en"
    identifier: str  # "urn:uuid:..."
    modified: str  # "AAAA-MM-DDTHH:MM:SSZ"


@dataclass(frozen=True)
class Resource:
    """Un recurso del EPUB: XHTML, CSS o imagen."""

    id: str  # NCName: letra inicial; solo [A-Za-z0-9._-]
    href: str  # relativo a OEBPS/, p. ej. "images/p0001.jpg"
    media_type: str
    properties: str | None = None  # p. ej. "cover-image"
    data: bytes | None = None  # contenido en memoria...
    source_path: Path | None = None  # ...o archivo en disco (exactamente uno de los dos)
    compress: bool = True  # False para JPEG


@dataclass(frozen=True)
class SpineItem:
    """Entrada del spine (orden de lectura) del EPUB."""

    idref: str
    properties: str | None = None  # "page-spread-left" / "page-spread-right"
    linear: bool = True


@dataclass
class TocEntry:
    """Entrada del índice (nav de TOC y NCX), con hijos opcionales."""

    title: str
    href: str  # p. ej. "text/c0001.xhtml#h0003"
    children: list[TocEntry] = field(default_factory=list)


@dataclass(frozen=True)
class Landmark:
    """Entrada del nav de landmarks ("cover" o "bodymatter")."""

    epub_type: str  # "cover" o "bodymatter"
    title: str
    href: str


@dataclass
class EpubPackage:
    """Todo lo necesario para escribir un EPUB, salvo nav, NCX y OPF en sí."""

    meta: BookMeta
    layout: Literal["fixed", "reflow"]
    resources: list[Resource]  # todo salvo nav.xhtml, toc.ncx y content.opf
    spine: list[SpineItem]
    toc: list[TocEntry]
    landmarks: list[Landmark]
    page_list: list[tuple[str, str]] = field(default_factory=list)  # (etiqueta, href); solo fijo
    original_resolution: tuple[int, int] | None = None  # solo fijo
    cover_image_id: str | None = None
