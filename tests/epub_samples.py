"""Paquetes EPUB de ejemplo para las pruebas del escritor (tarea 3) y otras.

Construyen ``EpubPackage`` completos y coherentes (válidos para
``check_package``/``write_epub``) sin depender de los pipelines reales de
``fixed/`` o ``reflow/``, que todavía no existen cuando se escribió este
módulo.
"""

from __future__ import annotations

from pathlib import Path

from pdf2epub.epub.model import BookMeta, EpubPackage, Landmark, Resource, SpineItem, TocEntry
from pdf2epub.epub.templates import FIXED_CSS, REFLOW_CSS, cover_body, reflow_doc_xhtml
from pdf_factory import make_jpeg


def sample_fixed_package(tmp_path: Path) -> EpubPackage:
    """Construye un paquete fijo de ejemplo: 3 páginas JPEG de 200×300.

    Los ids y hrefs siguen la convención de ``fixed/pipeline.py`` (§5.14).
    """
    img_dir = tmp_path / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    colors = [(200, 40, 40), (40, 200, 40), (40, 40, 200)]
    for i, color in enumerate(colors, start=1):
        (img_dir / f"p{i:04d}.jpg").write_bytes(make_jpeg(200, 300, color, f"P{i}"))

    meta = BookMeta(
        title="Libro de prueba fijo",
        authors=("Autora de prueba",),
        language="es",
        identifier="urn:uuid:11111111-1111-1111-1111-111111111111",
        modified="2026-01-01T00:00:00Z",
    )

    resources = [
        Resource("css", "css/fixed.css", "text/css", data=FIXED_CSS.encode("utf-8")),
    ]
    for i in range(1, 4):
        image_id = "cover-image" if i == 1 else f"img-p{i:04d}"
        properties = "cover-image" if i == 1 else None
        resources.append(
            Resource(
                image_id,
                f"images/p{i:04d}.jpg",
                "image/jpeg",
                properties=properties,
                source_path=img_dir / f"p{i:04d}.jpg",
                compress=False,
            )
        )
        xhtml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            "<!DOCTYPE html>\n"
            '<html xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="es" lang="es">\n'
            "<head>\n"
            '<meta charset="UTF-8"/>\n'
            f"<title>Libro de prueba fijo - {i}</title>\n"
            f'<meta name="viewport" content="width=200, height=300"/>\n'
            '<link rel="stylesheet" type="text/css" href="../css/fixed.css"/>\n'
            "</head>\n"
            "<body>\n"
            f'<div class="page"><img src="../images/p{i:04d}.jpg" width="200" height="300" '
            f'alt="{i}"/></div>\n'
            "</body>\n"
            "</html>\n"
        )
        resources.append(
            Resource(
                f"page-p{i:04d}",
                f"text/p{i:04d}.xhtml",
                "application/xhtml+xml",
                data=xhtml.encode("utf-8"),
            )
        )

    spine = [
        SpineItem("page-p0001", properties="page-spread-right"),
        SpineItem("page-p0002", properties="page-spread-left"),
        SpineItem("page-p0003", properties="page-spread-right"),
    ]
    toc = [
        TocEntry("Portada", "text/p0001.xhtml"),
        TocEntry("Inicio", "text/p0002.xhtml"),
    ]
    landmarks = [
        Landmark("cover", "Portada", "text/p0001.xhtml"),
        Landmark("bodymatter", "Inicio", "text/p0002.xhtml"),
    ]
    page_list = [("1", "text/p0001.xhtml"), ("2", "text/p0002.xhtml"), ("3", "text/p0003.xhtml")]

    return EpubPackage(
        meta=meta,
        layout="fixed",
        resources=resources,
        spine=spine,
        toc=toc,
        landmarks=landmarks,
        page_list=page_list,
        original_resolution=(200, 300),
        cover_image_id="cover-image",
    )


def sample_reflow_package(tmp_path: Path) -> EpubPackage:
    """Construye un paquete fluido de ejemplo: portada, 2 capítulos, 1 figura, 1 tabla y 1 lista.

    El índice tiene 2 niveles: cada capítulo con una sección hija. Los
    títulos usan los anchors ``h0001``–``h0004``.
    """
    img_dir = tmp_path / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    (img_dir / "cover.jpg").write_bytes(make_jpeg(300, 400, (10, 10, 120), "Portada"))
    (img_dir / "i0001_01.jpg").write_bytes(make_jpeg(300, 200, (20, 120, 200), "Figura"))

    meta = BookMeta(
        title="Libro de prueba fluido",
        authors=("Autor de prueba",),
        language="es",
        identifier="urn:uuid:22222222-2222-2222-2222-222222222222",
        modified="2026-01-01T00:00:00Z",
    )

    c1_body = (
        '<h1 id="h0001">Capítulo 1</h1>'
        "<p>Texto introductorio del capítulo 1.</p>"
        '<h2 id="h0002">Sección 1.1</h2>'
        "<p>Más texto de la sección 1.1.</p>"
        '<figure><img src="../images/i0001_01.jpg" alt=""/>'
        "<figcaption>Figura 1: prueba</figcaption></figure>"
        "<table><tbody><tr><td>A</td><td>B</td></tr><tr><td>1</td><td>2</td></tr></tbody></table>"
        "<ul><li>Primer elemento</li><li>Segundo elemento</li></ul>"
    )
    c2_body = (
        '<h1 id="h0003">Capítulo 2</h1>'
        "<p>Texto introductorio del capítulo 2.</p>"
        '<h2 id="h0004">Sección 2.1</h2>'
        "<p>Más texto de la sección 2.1.</p>"
    )

    resources = [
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
        Resource(
            "img-i0001_01",
            "images/i0001_01.jpg",
            "image/jpeg",
            source_path=img_dir / "i0001_01.jpg",
            compress=False,
        ),
        Resource(
            "c0001",
            "text/c0001.xhtml",
            "application/xhtml+xml",
            data=reflow_doc_xhtml(title=meta.title, lang=meta.language, body=c1_body).encode(
                "utf-8"
            ),
        ),
        Resource(
            "c0002",
            "text/c0002.xhtml",
            "application/xhtml+xml",
            data=reflow_doc_xhtml(title=meta.title, lang=meta.language, body=c2_body).encode(
                "utf-8"
            ),
        ),
    ]

    spine = [
        SpineItem("cover"),
        SpineItem("c0001"),
        SpineItem("c0002"),
    ]
    toc = [
        TocEntry(
            "Capítulo 1",
            "text/c0001.xhtml#h0001",
            children=[TocEntry("Sección 1.1", "text/c0001.xhtml#h0002")],
        ),
        TocEntry(
            "Capítulo 2",
            "text/c0002.xhtml#h0003",
            children=[TocEntry("Sección 2.1", "text/c0002.xhtml#h0004")],
        ),
    ]
    landmarks = [
        Landmark("cover", "Portada", "text/cover.xhtml"),
        Landmark("bodymatter", "Inicio", "text/c0001.xhtml"),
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
