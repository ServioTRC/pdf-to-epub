"""Estructura del libro fluido: párrafos, leyendas, títulos y capítulos.

Transforma la lista plana de ``Block`` que entrega ``reflow/extract.py`` en
los capítulos (``Chapter``) que usará ``reflow/render.py``. Ver §5.19 y
§6.7–§6.9, §6.11 y §6.12 del diseño.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from pathlib import Path

from pdf2epub.reflow.ir import Block, Chapter
from pdf2epub.reflow.text import TERMINAL_CHARS, finalize_runs, join_lines, runs_text

FIGURE_LIKE = frozenset({"figure", "caption", "table", "note"})
CHAPTER_MIN_COUNT = 3
PAGES_PER_FALLBACK_CHAPTER = 20


def _normalize_title(text: str) -> str:
    """Normaliza un título para comparar duplicados: espacios y mayúsculas."""
    return " ".join(text.split()).casefold()


def drop_decorative_figures(blocks: list[Block], img_dir: Path, page_total: int) -> list[Block]:
    """Elimina las figuras decorativas y evita duplicar archivos repetidos (§6.12)."""
    hashes: dict[str, str] = {}
    pages_by_hash: dict[str, set[int]] = {}
    for b in blocks:
        if b.kind != "figure" or b.image is None:
            continue
        digest = hashes.get(b.image)
        if digest is None:
            digest = hashlib.sha1((img_dir / b.image).read_bytes()).hexdigest()
            hashes[b.image] = digest
        pages_by_hash.setdefault(digest, set()).add(b.page)

    decorative = {
        h
        for h, pages in pages_by_hash.items()
        if len(pages) >= 3 and len(pages) >= 0.1 * page_total
    }

    first_image_for_hash: dict[str, str] = {}
    out: list[Block] = []
    for b in blocks:
        if b.kind == "figure" and b.image is not None:
            digest = hashes[b.image]
            if digest in decorative:
                continue
            first = first_image_for_hash.setdefault(digest, b.image)
            if first != b.image:
                b.image = first
        out.append(b)
    return out


def _should_merge(a: Block, b: Block) -> bool:
    """Decide si dos párrafos consecutivos forman en realidad uno solo (§6.7)."""
    ta, tb = runs_text(a.runs).rstrip(), runs_text(b.runs).lstrip()
    return bool(ta) and bool(tb) and ta[-1] not in TERMINAL_CHARS and tb[0].islower()


def merge_paragraphs(blocks: list[Block]) -> list[Block]:
    """Une párrafos que una columna o un salto de página partió en dos (§6.7)."""
    out: list[Block] = []
    i = 0
    n = len(blocks)
    while i < n:
        b = blocks[i]
        if b.kind != "paragraph":
            out.append(b)
            i += 1
            continue
        cur = b
        held: list[Block] = []
        j = i + 1
        while j < n:
            x = blocks[j]
            if x.kind in FIGURE_LIKE:
                held.append(x)
                j += 1
                continue
            if x.kind == "paragraph" and _should_merge(cur, x):
                cur = Block(
                    kind="paragraph",
                    page=cur.page,
                    bbox=cur.bbox,
                    size=cur.size,
                    runs=finalize_runs(join_lines([cur.runs, x.runs])),
                )
                j += 1
                continue
            break
        out.append(cur)
        out.extend(held)
        i = j
    return out


def attach_captions(blocks: list[Block]) -> list[Block]:
    """Asocia leyendas sueltas a la figura que les corresponde (§6.11)."""
    items = list(blocks)
    n = len(items)
    consumed = [False] * n

    # Primera pasada: figura seguida de leyenda.
    for i, b in enumerate(items):
        if b.kind != "figure" or b.caption is not None:
            continue
        j = i + 1
        if j < n and not consumed[j] and items[j].kind == "caption" and items[j].page == b.page:
            b.caption = list(items[j].runs)
            consumed[j] = True

    # Segunda pasada: leyenda suelta seguida de figura.
    for i, b in enumerate(items):
        if consumed[i] or b.kind != "caption":
            continue
        j = i + 1
        if (
            j < n
            and not consumed[j]
            and items[j].kind == "figure"
            and items[j].page == b.page
            and items[j].caption is None
        ):
            items[j].caption = list(b.runs)
            consumed[i] = True

    return [b for i, b in enumerate(items) if not consumed[i]]


def assign_heading_levels(blocks: list[Block]) -> list[Block]:
    """Calcula los niveles de título (1..4) por tamaño de letra de todo el documento (§6.8)."""
    char_sums: dict[float, int] = {}
    for b in blocks:
        if b.kind in ("paragraph", "list_item") and b.size > 0:
            char_sums[b.size] = char_sums.get(b.size, 0) + len(runs_text(b.runs))

    if char_sums:
        max_sum = max(char_sums.values())
        body_size = min(size for size, total in char_sums.items() if total == max_sum)
    else:
        body_size = 0.0

    headings = [b for b in blocks if b.kind == "heading"]
    for h in headings:
        if h.size < body_size - 0.25:
            h.kind = "label"
            h.level = 0

    remaining = [h for h in headings if h.kind == "heading"]
    if remaining:
        counts: dict[float, int] = {}
        for h in remaining:
            counts[h.size] = counts.get(h.size, 0) + 1
        sizes = sorted(counts, reverse=True)
        chapter_size = next((s for s in sizes if counts[s] >= CHAPTER_MIN_COUNT), sizes[0])
        level_for_size: dict[float, int] = {s: 1 for s in sizes if s >= chapter_size}
        smaller = [s for s in sizes if s < chapter_size]
        for pos, s in enumerate(smaller):
            level_for_size[s] = min(4, 2 + pos)
        for h in remaining:
            h.level = level_for_size[h.size]

    return blocks


def _remove_duplicate_title(chap_blocks: list[Block], title: str) -> None:
    """Quita, si está entre los 3 primeros, el título que repite el del marcador."""
    normalized = _normalize_title(title)
    for idx in range(min(3, len(chap_blocks))):
        block = chap_blocks[idx]
        if block.kind == "heading" and _normalize_title(runs_text(block.runs)) == normalized:
            del chap_blocks[idx]
            return


def _build_chapters_from_outline(
    blocks: list[Block], entries: list[tuple[str, int]]
) -> list[Chapter]:
    """Construye los capítulos a partir de los marcadores del PDF (modo marcadores, §6.9)."""
    chapters: list[Chapter] = []
    first_entry_page = entries[0][1]
    intro_blocks = [b for b in blocks if b.page < first_entry_page]
    if intro_blocks:
        chapters.append(Chapter("Inicio", intro_blocks, generated_heading=True))

    for i, (title, page) in enumerate(entries):
        end = entries[i + 1][1] if i + 1 < len(entries) else float("inf")
        chap_blocks = [b for b in blocks if page <= b.page < end]
        _remove_duplicate_title(chap_blocks, title)
        chapters.append(Chapter(title, chap_blocks, generated_heading=True))

    all_headings = [b for ch in chapters for b in ch.blocks if b.kind == "heading"]
    if all_headings:
        m = min(h.level for h in all_headings)
        for h in all_headings:
            h.level = min(4, h.level - m + 2)

    return chapters


def _build_chapters_from_titles(blocks: list[Block]) -> list[Chapter]:
    """Construye los capítulos a partir de los títulos de nivel 1 (modo títulos, §6.9)."""
    level1_idx = [i for i, b in enumerate(blocks) if b.kind == "heading" and b.level == 1]
    chapters: list[Chapter] = []
    first_idx = level1_idx[0]
    intro_blocks = blocks[:first_idx]
    if intro_blocks:
        chapters.append(Chapter("Inicio", intro_blocks, generated_heading=True))
    for j, idx in enumerate(level1_idx):
        end = level1_idx[j + 1] if j + 1 < len(level1_idx) else len(blocks)
        chap_blocks = blocks[idx:end]
        title = runs_text(chap_blocks[0].runs)
        chapters.append(Chapter(title, chap_blocks, generated_heading=False))
    return chapters


def _build_chapters_from_pages(blocks: list[Block]) -> list[Chapter]:
    """Agrupa las páginas en capítulos de tamaño fijo cuando no hay títulos (modo páginas, §6.9)."""
    pages_present: list[int] = []
    seen: set[int] = set()
    for b in blocks:
        if b.page not in seen:
            seen.add(b.page)
            pages_present.append(b.page)

    chapters: list[Chapter] = []
    for i in range(0, len(pages_present), PAGES_PER_FALLBACK_CHAPTER):
        batch_pages = set(pages_present[i : i + PAGES_PER_FALLBACK_CHAPTER])
        batch_blocks = [b for b in blocks if b.page in batch_pages]
        title = f"Páginas {min(batch_pages) + 1}–{max(batch_pages) + 1}"
        chapters.append(Chapter(title, batch_blocks, generated_heading=True))
    return chapters


def _filtered_outline_entries(
    blocks: list[Block], outline_entries: Sequence[tuple[int, str, int]]
) -> list[tuple[str, int]]:
    """Filtra y ordena las entradas de nivel 1, como describe el modo marcadores (§6.9)."""
    level1 = [(title, page) for level, title, page in outline_entries if level == 1]
    seen_pages: set[int] = set()
    dedup: list[tuple[str, int]] = []
    for title, page in level1:
        if page in seen_pages:
            continue
        seen_pages.add(page)
        dedup.append((title, page))
    dedup.sort(key=lambda e: e[1])

    first = min(b.page for b in blocks)
    last = max(b.page for b in blocks)
    before = [e for e in dedup if e[1] < first]
    within = [e for e in dedup if first <= e[1] <= last]
    if before and not any(page == first for _, page in within):
        last_title, _ = before[-1]
        within = [(last_title, first)] + within
    return within


def build_chapters(
    blocks: list[Block], outline_entries: Sequence[tuple[int, str, int]]
) -> list[Chapter]:
    """Agrupa los bloques en capítulos, con marcadores, títulos o páginas (§6.9)."""
    if not blocks:
        return []

    entries = _filtered_outline_entries(blocks, outline_entries)
    if len(entries) >= 2:
        return _build_chapters_from_outline(blocks, entries)

    if any(b.kind == "heading" and b.level == 1 for b in blocks):
        return _build_chapters_from_titles(blocks)

    return _build_chapters_from_pages(blocks)


def assign_anchors(chapters: list[Chapter]) -> None:
    """Asigna los anchors ``hNNNN`` a capítulos y títulos, en orden de lectura."""
    counter = 1
    for chapter in chapters:
        if chapter.generated_heading:
            chapter.anchor = f"h{counter:04d}"
            counter += 1
        for block in chapter.blocks:
            if block.kind == "heading":
                block.anchor = f"h{counter:04d}"
                counter += 1
        if not chapter.generated_heading:
            chapter.anchor = chapter.blocks[0].anchor if chapter.blocks else None
