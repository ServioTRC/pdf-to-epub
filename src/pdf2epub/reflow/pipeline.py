"""Pipeline del modo fluido: extrae, estructura y escribe el EPUB (§5.21 de design.md).

Convierte un PDF de texto corrido en un solo EPUB fluido: analiza las
páginas con PyMuPDF Layout (``reflow/extract.py``), reconstruye párrafos,
leyendas, títulos y capítulos (``reflow/structure.py``), los convierte a
XHTML (``reflow/render.py``) y escribe el paquete con ``epub/writer.py``.
"""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from pathlib import Path

from pdf2epub.epub.model import BookMeta, EpubPackage, Landmark, Resource, SpineItem
from pdf2epub.epub.templates import REFLOW_CSS, cover_body, reflow_doc_xhtml
from pdf2epub.epub.writer import write_epub
from pdf2epub.errors import Pdf2EpubError
from pdf2epub.imaging import render_page
from pdf2epub.options import Options, resolve_pages
from pdf2epub.pdfinfo import open_pdf, outline
from pdf2epub.progress import Progress
from pdf2epub.reflow.extract import extract_document
from pdf2epub.reflow.ir import Chapter
from pdf2epub.reflow.render import XhtmlFile, build_toc, chapter_files
from pdf2epub.reflow.structure import (
    assign_anchors,
    assign_heading_levels,
    attach_captions,
    build_chapters,
    drop_decorative_figures,
    merge_paragraphs,
)


def build_reflow_package(
    meta: BookMeta,
    files: Sequence[XhtmlFile],
    chapters: Sequence[Chapter],
    img_dir: Path,
) -> EpubPackage:
    """Construye el ``EpubPackage`` del libro fluido a partir de sus archivos XHTML (§5.21)."""
    resources: list[Resource] = [
        Resource("css", "css/book.css", "text/css", data=REFLOW_CSS.encode("utf-8")),
        Resource(
            "cover-image",
            "images/cover.jpg",
            "image/jpeg",
            properties="cover-image",
            source_path=img_dir / "cover.jpg",
            compress=False,
        ),
        Resource(
            "cover",
            "text/cover.xhtml",
            "application/xhtml+xml",
            data=reflow_doc_xhtml(title=meta.title, lang=meta.language, body=cover_body()).encode(
                "utf-8"
            ),
        ),
    ]

    seen_images: set[str] = set()
    for chapter in chapters:
        for block in chapter.blocks:
            if block.kind != "figure" or not block.image or block.image in seen_images:
                continue
            seen_images.add(block.image)
            resources.append(
                Resource(
                    "img-" + Path(block.image).stem,
                    f"images/{block.image}",
                    "image/jpeg",
                    source_path=img_dir / block.image,
                    compress=False,
                )
            )

    for f in files:
        resource_id = f.name.removesuffix(".xhtml")
        resources.append(
            Resource(
                resource_id,
                f"text/{f.name}",
                "application/xhtml+xml",
                data=reflow_doc_xhtml(title=f.title, lang=meta.language, body=f.body).encode(
                    "utf-8"
                ),
            )
        )

    spine = [SpineItem("cover")]
    spine.extend(SpineItem(f.name.removesuffix(".xhtml")) for f in files)

    toc = build_toc(chapters, files)
    landmarks = [
        Landmark("cover", "Portada", "text/cover.xhtml"),
        Landmark("bodymatter", "Inicio", f"text/{files[0].name}"),
    ]

    return EpubPackage(
        meta=meta,
        layout="reflow",
        resources=resources,
        spine=spine,
        toc=toc,
        landmarks=landmarks,
        cover_image_id="cover-image",
    )


def convert_reflow(
    pdf_path: Path,
    out_path: Path,
    options: Options,
    meta: BookMeta,
    progress: Progress,
) -> list[Path]:
    """Convierte un PDF al modo fluido y escribe un único EPUB (§5.21)."""
    doc = open_pdf(pdf_path)
    try:
        indices = resolve_pages(options.pages_spec, doc.page_count)
        outline_entries = outline(doc)

        with tempfile.TemporaryDirectory(prefix="pdf2epub-") as tmp:
            img_dir = Path(tmp) / "images"
            img_dir.mkdir(parents=True, exist_ok=True)

            page_blocks = extract_document(pdf_path, indices, img_dir, options, progress)
            blocks = [b for page in page_blocks for b in page]

            blocks = drop_decorative_figures(blocks, img_dir, len(indices))
            blocks = merge_paragraphs(blocks)
            blocks = attach_captions(blocks)
            blocks = assign_heading_levels(blocks)

            if not any(b.kind != "figure" for b in blocks):
                raise Pdf2EpubError(
                    "No se encontró texto para el modo fluido. Prueba con --layout fixed."
                )

            chapters = build_chapters(blocks, outline_entries)
            assign_anchors(chapters)
            files = chapter_files(chapters)

            rendered = render_page(
                doc[indices[0]],
                options.box_width,
                options.box_height,
                grayscale=options.grayscale,
                quality=options.jpeg_quality,
            )
            (img_dir / "cover.jpg").write_bytes(rendered.data)

            pkg = build_reflow_package(meta, files, chapters, img_dir)
            write_epub(pkg, out_path)

        return [out_path]
    finally:
        doc.close()
