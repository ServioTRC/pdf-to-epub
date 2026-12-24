"""Renderizado del IR fluido a XHTML (§5.20 y §6.10 de design.md).

Convierte los ``Chapter``/``Block`` que entrega ``reflow/structure.py`` en los
fragmentos de HTML que forman el ``<body>`` de cada archivo XHTML, repartidos
en archivos de como mucho ``MAX_XHTML_BYTES`` cada uno, y construye el índice
(``TocEntry``) a partir de esos archivos.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from pdf2epub.epub.model import TocEntry
from pdf2epub.epub.xmlutil import escape_attr, escape_text
from pdf2epub.reflow.ir import Block, Chapter, Run
from pdf2epub.reflow.text import runs_text

MAX_XHTML_BYTES = 250_000

# Bytes reservados para la plantilla (XML_DECL, DOCTYPE, head, body...) al
# calcular si un fragmento cabe en el archivo actual (§6.10).
_TEMPLATE_OVERHEAD_BYTES = 600


@dataclass
class XhtmlFile:
    """Un archivo XHTML del modo fluido, con el contenido de su ``<body>`` ya listo."""

    name: str  # "c0001.xhtml", "c0001-2.xhtml"... (relativo a OEBPS/text/)
    title: str
    body: str  # HTML del <body>, ya escapado
    anchors: list[str] = field(default_factory=list)  # ids de los títulos de este archivo, en orden


def runs_to_html(runs: Sequence[Run]) -> str:
    """Convierte una lista de runs en HTML, envolviendo negrita y cursiva."""
    parts: list[str] = []
    for r in runs:
        text = escape_text(r.text)
        if r.bold and r.italic:
            text = f"<strong><em>{text}</em></strong>"
        elif r.bold:
            text = f"<strong>{text}</strong>"
        elif r.italic:
            text = f"<em>{text}</em>"
        parts.append(text)
    return "".join(parts)


def _table_cell_html(cell: str) -> str:
    """Escapa una celda de tabla y convierte sus saltos de línea internos en ``<br/>``."""
    return escape_text(cell).replace("\n", "<br/>")


def block_to_html(block: Block) -> str:
    """Convierte un bloque en HTML (no admite ``list_item``: lo agrupa ``render_blocks``)."""
    if block.kind == "heading":
        level = min(max(block.level, 1), 4)
        anchor = escape_attr(block.anchor or "")
        return f'<h{level} id="{anchor}">{runs_to_html(block.runs)}</h{level}>'
    if block.kind == "paragraph":
        return f"<p>{runs_to_html(block.runs)}</p>"
    if block.kind == "caption":
        return f'<p class="caption">{runs_to_html(block.runs)}</p>'
    if block.kind == "note":
        return f'<p class="note">{runs_to_html(block.runs)}</p>'
    if block.kind == "label":
        return f'<p class="label">{runs_to_html(block.runs)}</p>'
    if block.kind == "figure":
        img = f'<img src="../images/{escape_attr(block.image or "")}" alt=""/>'
        figcaption = (
            f"<figcaption>{runs_to_html(block.caption)}</figcaption>" if block.caption else ""
        )
        return f"<figure>{img}{figcaption}</figure>"
    if block.kind == "table":
        rows_html = "".join(
            "<tr>" + "".join(f"<td>{_table_cell_html(cell)}</td>" for cell in row) + "</tr>"
            for row in (block.rows or [])
        )
        return f"<table><tbody>{rows_html}</tbody></table>"
    raise ValueError(f"block_to_html no admite bloques de tipo '{block.kind}'")


def render_blocks(blocks: Sequence[Block]) -> list[tuple[str, str | None]]:
    """Convierte una lista de bloques en fragmentos de HTML (§5.20).

    Las secuencias de ``list_item`` consecutivos se agrupan en un solo
    fragmento ``<ul>``. Devuelve, por fragmento, el anchor de su título (si
    lo tiene) o ``None``.
    """
    out: list[tuple[str, str | None]] = []
    i = 0
    n = len(blocks)
    while i < n:
        block = blocks[i]
        if block.kind == "list_item":
            items: list[str] = []
            while i < n and blocks[i].kind == "list_item":
                items.append(f"<li>{runs_to_html(blocks[i].runs)}</li>")
                i += 1
            out.append(("<ul>" + "".join(items) + "</ul>", None))
            continue
        anchor = block.anchor if block.kind == "heading" else None
        out.append((block_to_html(block), anchor))
        i += 1
    return out


def _split_into_files(
    fragments: Sequence[tuple[str, str | None]], max_bytes: int
) -> list[list[tuple[str, str | None]]]:
    """Reparte los fragmentos de un capítulo en archivos de como mucho ``max_bytes`` (§6.10)."""
    files: list[list[tuple[str, str | None]]] = []
    current: list[tuple[str, str | None]] = []
    current_size = _TEMPLATE_OVERHEAD_BYTES
    for frag, anchor in fragments:
        frag_size = len(frag.encode("utf-8")) + 1
        if current and current_size + frag_size > max_bytes:
            files.append(current)
            current = []
            current_size = _TEMPLATE_OVERHEAD_BYTES
        current.append((frag, anchor))
        current_size += frag_size
    if current or not files:
        files.append(current)
    return files


def chapter_files(chapters: Sequence[Chapter], max_bytes: int = MAX_XHTML_BYTES) -> list[XhtmlFile]:
    """Convierte cada capítulo en uno o varios ``XhtmlFile`` (§5.20 y §6.10)."""
    out: list[XhtmlFile] = []
    for k, chapter in enumerate(chapters, start=1):
        fragments: list[tuple[str, str | None]] = []
        if chapter.generated_heading:
            heading = (
                f'<h1 id="{escape_attr(chapter.anchor or "")}">{escape_text(chapter.title)}</h1>'
            )
            fragments.append((heading, chapter.anchor))
        fragments.extend(render_blocks(chapter.blocks))

        for m, file_fragments in enumerate(_split_into_files(fragments, max_bytes), start=1):
            name = f"c{k:04d}.xhtml" if m == 1 else f"c{k:04d}-{m}.xhtml"
            body = "".join(frag for frag, _anchor in file_fragments)
            anchors = [a for _frag, a in file_fragments if a is not None]
            out.append(XhtmlFile(name=name, title=chapter.title, body=body, anchors=anchors))
    return out


def build_toc(chapters: Sequence[Chapter], files: Sequence[XhtmlFile]) -> list[TocEntry]:
    """Construye el índice del libro: un capítulo por entrada y, como hijos, los títulos del
    nivel más alto (el número menor, a partir de 2) que haya en cada capítulo (§5.20)."""
    anchor_href: dict[str, str] = {}
    for f in files:
        for anchor in f.anchors:
            anchor_href[anchor] = f"text/{f.name}#{anchor}"

    toc: list[TocEntry] = []
    for chapter in chapters:
        href = anchor_href.get(chapter.anchor, "") if chapter.anchor else ""
        entry = TocEntry(chapter.title, href)
        sub_levels = [b.level for b in chapter.blocks if b.kind == "heading" and b.level >= 2]
        child_level = min(sub_levels, default=None)
        for block in chapter.blocks:
            if block.kind == "heading" and block.level == child_level and block.anchor:
                child_href = anchor_href.get(block.anchor, "")
                entry.children.append(TocEntry(runs_text(block.runs), child_href))
        toc.append(entry)
    return toc
