"""Pipeline del modo fijo: renderiza páginas y construye el EPUB (§5.14 de design.md).

Convierte un PDF (o la selección de páginas que pida el usuario) en uno o
varios EPUB de maquetación fija: cada página del PDF se renderiza como una
sola imagen a pantalla completa. El renderizado se reparte entre varios
procesos con ``ProcessPoolExecutor`` (patrón ``spawn``, análogo al de
``reflow/extract.py`` pero independiente: este módulo usa su propio PDF
abierto por proceso).
"""

from __future__ import annotations

import multiprocessing
import signal
import tempfile
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from pdf2epub.epub.model import BookMeta, EpubPackage, Landmark, Resource, SpineItem, TocEntry
from pdf2epub.epub.templates import FIXED_CSS, fixed_page_xhtml
from pdf2epub.epub.writer import write_epub
from pdf2epub.errors import Pdf2EpubError
from pdf2epub.fixed.split import plan_parts
from pdf2epub.imaging import render_page
from pdf2epub.metadata import part_meta
from pdf2epub.options import Options, resolve_pages
from pdf2epub.pdfinfo import open_pdf, outline
from pdf2epub.progress import Progress

PART_FIXED_OVERHEAD = 16_384  # bytes por EPUB (OPF, nav, ncx, CSS, zip)
PART_PAGE_OVERHEAD = 2_048  # bytes por página (XHTML y entradas)

# Proceso hijo: documento abierto por `_init_worker`. Independiente del de
# `reflow/extract.py`: cada módulo gestiona su propio proceso y su propio PDF.
_WORKER_DOC: pymupdf.Document | None = None


@dataclass(frozen=True)
class PageImage:
    """Metadatos de una página ya renderizada a JPEG (sin los bytes en memoria)."""

    index: int  # índice desde 0 en el PDF
    label: str  # page.get_label() o str(index + 1)
    filename: str  # f"p{index + 1:04d}.jpg"
    width: int
    height: int
    size: int  # bytes del JPEG


def part_output_path(out_path: Path, part: int, total: int) -> Path:
    """Calcula la ruta de salida de una parte (sin sufijo si solo hay una)."""
    if total == 1:
        return out_path
    return out_path.with_name(f"{out_path.stem}_parte{part}de{total}.epub")


def _init_worker(pdf_path: str, ignore_sigint: bool = False) -> None:
    """Inicializador de cada proceso hijo: abre el PDF y silencia los mensajes de MuPDF.

    Con ``ignore_sigint`` (solo en los procesos hijos del pool), Ctrl+C lo
    gestiona el proceso principal, sin que cada hijo imprima su propia traza.
    """
    global _WORKER_DOC
    if ignore_sigint:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    _WORKER_DOC = pymupdf.open(pdf_path, filetype="pdf")


def _render_page_task(
    index: int, box_w: int, box_h: int, grayscale: bool, quality: int, img_dir: str
) -> PageImage:
    """Renderiza una página con `_WORKER_DOC` y la escribe en `img_dir`."""
    assert _WORKER_DOC is not None
    page = _WORKER_DOC[index]
    rendered = render_page(page, box_w, box_h, grayscale=grayscale, quality=quality)
    label = page.get_label() or str(index + 1)
    filename = f"p{index + 1:04d}.jpg"
    (Path(img_dir) / filename).write_bytes(rendered.data)
    return PageImage(
        index=index,
        label=label,
        filename=filename,
        width=rendered.width,
        height=rendered.height,
        size=len(rendered.data),
    )


def render_pages(
    pdf_path: Path,
    indices: Sequence[int],
    img_dir: Path,
    options: Options,
    progress: Progress,
) -> list[PageImage]:
    """Renderiza las páginas indicadas a JPEG, en paralelo si hace falta (§5.14)."""
    global _WORKER_DOC
    img_dir.mkdir(parents=True, exist_ok=True)
    box_w, box_h = options.box_width, options.box_height
    grayscale, quality = options.grayscale, options.jpeg_quality

    progress.start("Renderizando páginas", len(indices))
    try:
        results: dict[int, PageImage] = {}
        jobs = min(options.jobs, len(indices)) if indices else 1
        if jobs <= 1:
            _init_worker(str(pdf_path))
            try:
                for index in indices:
                    try:
                        results[index] = _render_page_task(
                            index, box_w, box_h, grayscale, quality, str(img_dir)
                        )
                    except Exception as exc:
                        raise Pdf2EpubError(
                            f"Error al renderizar la página {index + 1}: {exc}"
                        ) from exc
                    progress.advance()
            finally:
                if _WORKER_DOC is not None:
                    _WORKER_DOC.close()
                _WORKER_DOC = None
        else:
            ctx = multiprocessing.get_context("spawn")
            executor = ProcessPoolExecutor(
                max_workers=jobs,
                mp_context=ctx,
                initializer=_init_worker,
                initargs=(str(pdf_path), True),
            )
            futures = {
                executor.submit(
                    _render_page_task, index, box_w, box_h, grayscale, quality, str(img_dir)
                ): index
                for index in indices
            }
            try:
                for future in as_completed(futures):
                    index = futures[future]
                    try:
                        results[index] = future.result()
                    except Exception as exc:
                        raise Pdf2EpubError(
                            f"Error al renderizar la página {index + 1}: {exc}"
                        ) from exc
                    progress.advance()
            except BaseException:
                # Un fallo de página o un Ctrl+C: no esperamos a las páginas pendientes.
                executor.shutdown(wait=False, cancel_futures=True)
                raise
            executor.shutdown(wait=True)
        return [results[i] for i in indices]
    finally:
        progress.finish()


def _build_fixed_toc(
    pages: Sequence[PageImage],
    part: int,
    parts: int,
    outline_entries: Sequence[tuple[int, str, int]],
    href: Callable[[PageImage], str],
) -> list[TocEntry]:
    """Construye el índice de una parte del EPUB fijo (§5.14: a partir de los marcadores)."""
    page_by_index = {p.index: p for p in pages}
    relevant = [
        (level, title, page_index)
        for level, title, page_index in outline_entries
        if level <= 2 and page_index in page_by_index
    ]

    if relevant:
        seen_hrefs: set[str] = set()
        entries: list[TocEntry] = []
        last_main: TocEntry | None = None
        for level, title, page_index in relevant:
            h = href(page_by_index[page_index])
            if h in seen_hrefs:
                continue
            if level == 1 or last_main is None:
                entry = TocEntry(title, h)
                seen_hrefs.add(h)
                entries.append(entry)
                last_main = entry
            else:
                seen_hrefs.add(h)
                last_main.children.append(TocEntry(title, h))

        first_page_index = relevant[0][2]
        if first_page_index != pages[0].index:
            prefix_title = "Portada" if part == 1 else f"Parte {part} de {parts}"
            entries.insert(0, TocEntry(prefix_title, href(pages[0])))
        return entries

    if part == 1:
        entries = [TocEntry("Portada", href(pages[0]))]
        if len(pages) > 1:
            entries.append(TocEntry("Inicio", href(pages[1])))
        return entries
    return [TocEntry(f"Parte {part} de {parts}", href(pages[0]))]


def build_fixed_package(
    meta: BookMeta,
    pages: Sequence[PageImage],
    img_dir: Path,
    *,
    part: int,
    parts: int,
    cover: PageImage,
    outline_entries: Sequence[tuple[int, str, int]],
) -> EpubPackage:
    """Construye el ``EpubPackage`` de una parte del EPUB fijo (§5.14).

    ``meta`` ya debe venir ajustado a la parte (ver ``metadata.part_meta``).
    ``cover`` es siempre la primera página del documento completo, aunque no
    forme parte de esta parte (partes 2 y siguientes necesitan su imagen de
    todos modos, para que Calibre y Kindle muestren la portada correcta).
    """

    def href(p: PageImage) -> str:
        return f"text/p{p.index + 1:04d}.xhtml"

    page_set = {p.index for p in pages}
    resources: list[Resource] = [
        Resource("css", "css/fixed.css", "text/css", data=FIXED_CSS.encode("utf-8")),
    ]
    if cover.index not in page_set:
        resources.append(
            Resource(
                "cover-image",
                f"images/{cover.filename}",
                "image/jpeg",
                properties="cover-image",
                source_path=img_dir / cover.filename,
                compress=False,
            )
        )

    spine: list[SpineItem] = []
    for p in pages:
        n = p.index + 1
        is_cover = p.index == cover.index
        image_id = "cover-image" if is_cover else f"img-p{n:04d}"
        resources.append(
            Resource(
                image_id,
                f"images/{p.filename}",
                "image/jpeg",
                properties="cover-image" if is_cover else None,
                source_path=img_dir / p.filename,
                compress=False,
            )
        )
        page_id = f"page-p{n:04d}"
        resources.append(
            Resource(
                page_id,
                href(p),
                "application/xhtml+xml",
                data=fixed_page_xhtml(
                    title=meta.title,
                    lang=meta.language,
                    label=p.label,
                    image_name=p.filename,
                    width=p.width,
                    height=p.height,
                ).encode("utf-8"),
            )
        )
        spine.append(
            SpineItem(
                page_id,
                properties="page-spread-right" if n % 2 == 1 else "page-spread-left",
            )
        )

    toc = _build_fixed_toc(pages, part, parts, outline_entries, href)

    if part == 1:
        landmarks = [
            Landmark("cover", "Portada", href(pages[0])),
            Landmark("bodymatter", "Inicio", href(pages[1] if len(pages) > 1 else pages[0])),
        ]
    else:
        landmarks = [Landmark("bodymatter", "Inicio", href(pages[0]))]

    page_list = [(p.label, href(p)) for p in pages]
    original_resolution = (max(p.width for p in pages), max(p.height for p in pages))

    return EpubPackage(
        meta=meta,
        layout="fixed",
        resources=resources,
        spine=spine,
        toc=toc,
        landmarks=landmarks,
        page_list=page_list,
        original_resolution=original_resolution,
        cover_image_id="cover-image",
    )


def convert_fixed(
    pdf_path: Path,
    out_path: Path,
    options: Options,
    meta: BookMeta,
    progress: Progress,
) -> list[Path]:
    """Convierte un PDF al modo fijo y escribe uno o varios EPUB (§5.14)."""
    doc = open_pdf(pdf_path)
    try:
        indices = resolve_pages(options.pages_spec, doc.page_count)
        outline_entries = outline(doc)
    finally:
        doc.close()

    with tempfile.TemporaryDirectory(prefix="pdf2epub-") as tmp:
        img_dir = Path(tmp) / "images"
        pages = render_pages(pdf_path, indices, img_dir, options, progress)

        if options.max_part_bytes == 0:
            ranges = [(0, len(pages))]
        else:
            budget = options.max_part_bytes - PART_FIXED_OVERHEAD - pages[0].size
            costs = [p.size + PART_PAGE_OVERHEAD for p in pages]
            if sum(costs) <= budget:
                ranges = [(0, len(pages))]
            else:
                try:
                    ranges = plan_parts(costs, budget)
                except ValueError as exc:
                    max_mb = options.max_part_bytes / 1_000_000
                    raise Pdf2EpubError(
                        f"No se puede dividir el EPUB en partes de como mucho {max_mb:.0f} MB "
                        f"({exc}). Prueba a subir --max-part-mb."
                    ) from exc

        total = len(ranges)
        cover = pages[0]
        written: list[Path] = []
        try:
            for part_num, (start, end) in enumerate(ranges, start=1):
                part_pages = pages[start:end]
                part_meta_value = part_meta(meta, part_num, total) if total > 1 else meta
                pkg = build_fixed_package(
                    part_meta_value,
                    part_pages,
                    img_dir,
                    part=part_num,
                    parts=total,
                    cover=cover,
                    outline_entries=outline_entries,
                )
                out_part = part_output_path(out_path, part_num, total)
                write_epub(pkg, out_part)
                written.append(out_part)
        except BaseException:
            # Si falla una parte (incluido un Ctrl+C), no dejamos el libro a medias:
            # se borran las partes que esta llamada ya había escrito.
            for p in written:
                p.unlink(missing_ok=True)
            raise
        return written
