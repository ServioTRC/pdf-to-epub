"""Extracción de bloques de contenido con PyMuPDF Layout (§5.18 de design.md).

Convierte el JSON de ``pymupdf4llm.to_json`` en listas de ``Block`` (§5.15),
corrigiendo el orden de lectura y reconstruyendo líneas y párrafos con las
utilidades de ``reflow/order.py`` y ``reflow/text.py``.
"""

from __future__ import annotations

import json
import multiprocessing
import signal
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pymupdf
import pymupdf4llm

from pdf2epub.imaging import render_clip
from pdf2epub.options import Options
from pdf2epub.progress import Progress
from pdf2epub.reflow.ir import Block
from pdf2epub.reflow.order import reading_order
from pdf2epub.reflow.text import (
    finalize_runs,
    join_lines,
    line_from_spans,
    normalize_text,
    round_half,
    split_paragraphs,
    strip_bullet,
)

SKIP_CLASSES = frozenset({"page-header", "page-footer"})
HEADING_CLASSES = frozenset({"section-header", "title"})
IMAGE_CLASSES = frozenset({"picture", "formula"})
TEXT_KINDS = {
    "text": "paragraph",
    "list-item": "list_item",
    "caption": "caption",
    "footnote": "note",
}
MIN_PICTURE_PT = 24.0
CHUNK_PAGES = 8
MAX_REFLOW_JOBS = 3  # medido en la tarea 16: igual de rápido que 4 y con menos memoria

BBox = tuple[float, float, float, float]

# Proceso hijo: documento abierto por `_init_worker`. Independiente del de
# `fixed/pipeline.py`: cada módulo gestiona su propio proceso y su propio PDF.
_WORKER_DOC: pymupdf.Document | None = None


def _clean_table_cell(cell: str | None) -> str:
    """Limpia una celda de tabla línea a línea, conservando los saltos internos."""
    parts = (normalize_text(piece).strip() for piece in (cell or "").split("\n"))
    return "\n".join(p for p in parts if p)


def _dominant_size(textlines: Sequence[dict]) -> float:
    """Tamaño de letra dominante de una caja: el que suma más caracteres (empate: el menor)."""
    counts: dict[float, int] = {}
    for tl in textlines:
        for span in tl.get("spans", []):
            size = round_half(span["size"])
            counts[size] = counts.get(size, 0) + len(span["text"])
    if not counts:
        return 0.0
    best_size, _ = max(counts.items(), key=lambda item: (item[1], -item[0]))
    return best_size


def page_to_blocks(
    page_json: dict,
    page: pymupdf.Page,
    img_dir: Path,
    *,
    max_side: int,
    quality: int,
    grayscale: bool,
) -> list[Block]:
    """Convierte las cajas de una página (del JSON de Layout) en bloques del IR.

    ``page_json`` es un elemento de ``json.loads(pymupdf4llm.to_json(...))["pages"]``
    y ``page`` es el ``pymupdf.Page`` correspondiente.
    """
    index = page_json["page_number"] - 1
    boxes = [b for b in page_json["boxes"] if b["boxclass"] not in SKIP_CLASSES]
    order = reading_order([(b["x0"], b["y0"], b["x1"], b["y1"]) for b in boxes])

    blocks: list[Block] = []
    picture_count = 0
    for i in order:
        b = boxes[i]
        boxclass = b["boxclass"]
        bbox: BBox = (b["x0"], b["y0"], b["x1"], b["y1"])

        if boxclass in IMAGE_CLASSES:
            width, height = bbox[2] - bbox[0], bbox[3] - bbox[1]
            if width < MIN_PICTURE_PT or height < MIN_PICTURE_PT:
                continue
            rendered = render_clip(
                page, pymupdf.Rect(bbox), max_side, grayscale=grayscale, quality=quality
            )
            if rendered is None:
                continue
            picture_count += 1
            filename = f"i{index + 1:04d}_{picture_count:02d}.jpg"
            (img_dir / filename).write_bytes(rendered.data)
            blocks.append(
                Block(
                    kind="figure",
                    page=index,
                    bbox=bbox,
                    image=filename,
                    image_size=(rendered.width, rendered.height),
                )
            )
            continue

        if boxclass == "table":
            raw_rows = (b.get("table") or {}).get("extract") or []
            rows = []
            for row in raw_rows:
                cleaned = [_clean_table_cell(cell) for cell in row]
                if any(cell for cell in cleaned):
                    rows.append(cleaned)
            if rows:
                blocks.append(Block(kind="table", page=index, bbox=bbox, rows=rows))
            continue

        textlines = b.get("textlines") or []
        lines = [ln for ln in (line_from_spans(tl["spans"]) for tl in textlines) if ln is not None]
        if not lines:
            continue

        if boxclass in HEADING_CLASSES:
            runs = finalize_runs(join_lines([ln.runs for ln in lines]))
            if not runs:
                continue
            size = round_half(max(ln.size for ln in lines))
            blocks.append(Block(kind="heading", page=index, bbox=bbox, runs=runs, size=size))
            continue

        kind = TEXT_KINDS.get(boxclass, "paragraph")
        size = _dominant_size(textlines)
        if kind == "paragraph":
            for group in split_paragraphs(lines, b["x1"]):
                runs = finalize_runs(join_lines([ln.runs for ln in group]))
                if not runs:
                    continue
                blocks.append(Block(kind="paragraph", page=index, bbox=bbox, runs=runs, size=size))
        else:
            runs = finalize_runs(join_lines([ln.runs for ln in lines]))
            if kind == "list_item":
                runs = strip_bullet(runs)
            if not runs:
                continue
            blocks.append(Block(kind=kind, page=index, bbox=bbox, runs=runs, size=size))

    return blocks


def _init_worker(pdf_path: str, ignore_sigint: bool = False) -> None:
    """Inicializador de cada proceso hijo: abre el PDF y silencia los mensajes de MuPDF.

    Con ``ignore_sigint`` (en los procesos hijos del pool), ignora SIGINT para que
    Ctrl+C lo gestione el proceso principal sin que cada hijo muestre su propia traza.
    """
    global _WORKER_DOC
    if ignore_sigint:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    _WORKER_DOC = pymupdf.open(pdf_path, filetype="pdf")


def _extract_chunk(
    chunk: Sequence[int], img_dir: str, max_side: int, quality: int, grayscale: bool
) -> list[tuple[int, list[Block]]]:
    """Analiza con Layout un bloque de páginas y devuelve sus bloques (usa `_WORKER_DOC`)."""
    assert _WORKER_DOC is not None
    raw = pymupdf4llm.to_json(
        _WORKER_DOC,
        pages=list(chunk),
        use_ocr=False,
        write_images=False,
        embed_images=False,
        show_progress=False,
    )
    data = json.loads(raw)
    out: list[tuple[int, list[Block]]] = []
    for page_json in data["pages"]:
        page_number = page_json["page_number"]
        page = _WORKER_DOC[page_number - 1]
        blocks = page_to_blocks(
            page_json, page, Path(img_dir), max_side=max_side, quality=quality, grayscale=grayscale
        )
        out.append((page_number - 1, blocks))
    return out


def extract_document(
    pdf_path: Path,
    indices: Sequence[int],
    img_dir: Path,
    options: Options,
    progress: Progress,
) -> list[list[Block]]:
    """Analiza el PDF con Layout, en paralelo por bloques de páginas, y devuelve sus bloques."""
    global _WORKER_DOC
    chunks = [list(indices[i : i + CHUNK_PAGES]) for i in range(0, len(indices), CHUNK_PAGES)]
    max_side = options.reflow_image_max_side
    quality = options.jpeg_quality
    grayscale = options.grayscale

    progress.start("Analizando páginas", len(indices))
    try:
        results: dict[int, list[Block]] = {}
        jobs = min(options.jobs, MAX_REFLOW_JOBS, len(chunks)) if chunks else 1
        if jobs <= 1:
            _init_worker(str(pdf_path))
            try:
                for chunk in chunks:
                    for page_index, blocks in _extract_chunk(
                        chunk, str(img_dir), max_side, quality, grayscale
                    ):
                        results[page_index] = blocks
                    progress.advance(len(chunk))
            finally:
                if _WORKER_DOC is not None:
                    _WORKER_DOC.close()
                _WORKER_DOC = None
        else:
            ctx = multiprocessing.get_context("spawn")
            with ProcessPoolExecutor(
                max_workers=jobs,
                mp_context=ctx,
                initializer=_init_worker,
                initargs=(str(pdf_path), True),
            ) as executor:
                futures = {
                    executor.submit(
                        _extract_chunk, chunk, str(img_dir), max_side, quality, grayscale
                    ): chunk
                    for chunk in chunks
                }
                try:
                    for future in as_completed(futures):
                        for page_index, blocks in future.result():
                            results[page_index] = blocks
                        progress.advance(len(futures[future]))
                except BaseException:
                    executor.shutdown(wait=False, cancel_futures=True)
                    raise
        return [results[i] for i in indices]
    finally:
        progress.finish()
