"""Plantillas del EPUB: CSS, OPF, nav, NCX y XHTML (§7 de design.md).

El código de este módulo es el de §7.2 de ``design.md``, copiado tal cual
(solo se añaden docstrings): ya pasa ``ruff format --check`` y
``ruff check``, y los EPUB que produce pasan epubcheck 5.4.0 sin errores
ni avisos.
"""

from __future__ import annotations

from pdf2epub.epub.model import EpubPackage, TocEntry
from pdf2epub.epub.xmlutil import escape_attr, escape_text

XML_DECL = '<?xml version="1.0" encoding="UTF-8"?>'
XHTML_OPEN = (
    '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
    'xml:lang="{lang}" lang="{lang}">'
)

FIXED_CSS = """@page { margin: 0; }
html, body { margin: 0; padding: 0; }
body { text-align: center; }
div.page { margin: 0; padding: 0; }
div.page img {
  display: block; margin: 0 auto; width: auto; height: auto;
  max-width: 100%; max-height: 100vh;
}
"""

REFLOW_CSS = """html, body { margin: 0; padding: 0; }
body { font-family: serif; line-height: 1.4; }
h1, h2, h3, h4 {
  font-family: sans-serif; line-height: 1.2; page-break-after: avoid; break-after: avoid;
}
h1 { font-size: 1.6em; margin: 1.2em 0 0.6em; }
h2 { font-size: 1.3em; margin: 1.0em 0 0.5em; }
h3 { font-size: 1.1em; margin: 0.9em 0 0.4em; }
h4 { font-size: 1.0em; margin: 0.8em 0 0.3em; }
p { margin: 0 0 0.6em; text-indent: 0; text-align: justify; }
p.caption, figcaption {
  font-size: 0.85em; font-style: italic; text-align: left; margin: 0.3em 0 1em;
}
p.label { font-family: sans-serif; font-weight: bold; font-size: 0.9em; margin: 0.6em 0 0.2em; }
p.note { font-size: 0.85em; }
figure {
  margin: 1em 0; padding: 0; text-align: center; page-break-inside: avoid; break-inside: avoid;
}
figure img { max-width: 100%; max-height: 95vh; height: auto; }
table { border-collapse: collapse; margin: 1em 0; font-size: 0.85em; width: 100%; }
td { border: 1px solid #888; padding: 0.2em 0.4em; vertical-align: top; text-align: left; }
ul { margin: 0 0 0.6em 1.2em; padding: 0; }
div.cover { margin: 0; padding: 0; text-align: center; }
div.cover img { max-width: 100%; max-height: 100vh; height: auto; }
"""

FIXED_META = (
    '<meta property="rendition:layout">pre-paginated</meta>',
    '<meta property="rendition:orientation">auto</meta>',
    '<meta property="rendition:spread">landscape</meta>',
    '<meta name="fixed-layout" content="true"/>',
    '<meta name="original-resolution" content="{w}x{h}"/>',
    '<meta name="book-type" content="comic"/>',
    '<meta name="primary-writing-mode" content="horizontal-lr"/>',
    '<meta name="zero-gutter" content="true"/>',
    '<meta name="zero-margin" content="true"/>',
    '<meta name="ke-border-color" content="#FFFFFF"/>',
    '<meta name="ke-border-width" content="0"/>',
    '<meta name="orientation-lock" content="none"/>',
    '<meta name="region-mag" content="false"/>',
)


_CONTAINER_LINES = [
    XML_DECL,
    '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">',
    "<rootfiles>",
    '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>',
    "</rootfiles>",
    "</container>",
]


def container_xml() -> str:
    """Genera ``META-INF/container.xml``."""
    return "\n".join(_CONTAINER_LINES) + "\n"


def package_opf(pkg: EpubPackage) -> str:
    """Genera ``OEBPS/content.opf`` a partir del paquete."""
    m = pkg.meta
    lang = escape_attr(m.language)
    lines = [
        XML_DECL,
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
        f'unique-identifier="bookid" xml:lang="{lang}">',
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">',
        f'<dc:identifier id="bookid">{escape_text(m.identifier)}</dc:identifier>',
        f"<dc:title>{escape_text(m.title)}</dc:title>",
        f"<dc:language>{escape_text(m.language)}</dc:language>",
    ]
    lines += [f"<dc:creator>{escape_text(a)}</dc:creator>" for a in m.authors]
    lines.append(f'<meta property="dcterms:modified">{escape_text(m.modified)}</meta>')
    if pkg.cover_image_id:
        lines.append(f'<meta name="cover" content="{escape_attr(pkg.cover_image_id)}"/>')
    if pkg.layout == "fixed":
        w, h = pkg.original_resolution
        lines += [x.format(w=w, h=h) for x in FIXED_META]
    lines += [
        "</metadata>",
        "<manifest>",
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
    ]
    for r in pkg.resources:
        props = f' properties="{escape_attr(r.properties)}"' if r.properties else ""
        lines.append(
            f'<item id="{escape_attr(r.id)}" href="{escape_attr(r.href)}" '
            f'media-type="{escape_attr(r.media_type)}"{props}/>'
        )
    lines.append("</manifest>")
    ppd = ' page-progression-direction="ltr"' if pkg.layout == "fixed" else ""
    lines.append(f'<spine toc="ncx"{ppd}>')
    for s in pkg.spine:
        props = f' properties="{escape_attr(s.properties)}"' if s.properties else ""
        linear = "" if s.linear else ' linear="no"'
        lines.append(f'<itemref idref="{escape_attr(s.idref)}"{props}{linear}/>')
    lines += ["</spine>", "</package>"]
    return "\n".join(lines) + "\n"


def _toc_items(entries: list[TocEntry]) -> list[str]:
    """Genera los ``<li>`` del nav de TOC, con sus hijos anidados."""
    out: list[str] = []
    for e in entries:
        link = f'<li><a href="{escape_attr(e.href)}">{escape_text(e.title)}</a>'
        if e.children:
            out += [link, "<ol>", *_toc_items(e.children), "</ol>", "</li>"]
        else:
            out.append(link + "</li>")
    return out


def nav_xhtml(pkg: EpubPackage) -> str:
    """Genera ``OEBPS/nav.xhtml`` (TOC, landmarks y, en modo fijo, page-list)."""
    m = pkg.meta
    lang = escape_attr(m.language)
    lines = [
        XML_DECL,
        "<!DOCTYPE html>",
        XHTML_OPEN.format(lang=lang),
        "<head>",
        '<meta charset="UTF-8"/>',
        f"<title>{escape_text(m.title)}</title>",
        "</head>",
        "<body>",
        '<nav epub:type="toc" id="toc">',
        "<h1>Contenido</h1>",
        "<ol>",
        *_toc_items(pkg.toc),
        "</ol>",
        "</nav>",
        '<nav epub:type="landmarks" id="landmarks" hidden="">',
        "<ol>",
    ]
    lines += [
        f'<li><a epub:type="{escape_attr(lm.epub_type)}" href="{escape_attr(lm.href)}">'
        f"{escape_text(lm.title)}</a></li>"
        for lm in pkg.landmarks
    ]
    lines += ["</ol>", "</nav>"]
    if pkg.page_list:
        lines += ['<nav epub:type="page-list" id="page-list" hidden="">', "<ol>"]
        lines += [
            f'<li><a href="{escape_attr(href)}">{escape_text(label)}</a></li>'
            for label, href in pkg.page_list
        ]
        lines += ["</ol>", "</nav>"]
    lines += ["</body>", "</html>"]
    return "\n".join(lines) + "\n"


def toc_ncx(pkg: EpubPackage) -> str:
    """Genera ``OEBPS/toc.ncx`` a partir del índice del paquete."""
    m = pkg.meta
    depth = 2 if any(e.children for e in pkg.toc) else 1
    counter = 0

    def points(entries: list[TocEntry]) -> list[str]:
        nonlocal counter
        out: list[str] = []
        for e in entries:
            counter += 1
            head = (
                f'<navPoint id="np-{counter}" playOrder="{counter}"><navLabel><text>'
                f'{escape_text(e.title)}</text></navLabel><content src="{escape_attr(e.href)}"/>'
            )
            if e.children:
                out += [head, *points(e.children), "</navPoint>"]
            else:
                out.append(head + "</navPoint>")
        return out

    lines = [
        XML_DECL,
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" '
        f'xml:lang="{escape_attr(m.language)}">',
        "<head>",
        f'<meta name="dtb:uid" content="{escape_attr(m.identifier)}"/>',
        f'<meta name="dtb:depth" content="{depth}"/>',
        '<meta name="dtb:totalPageCount" content="0"/>',
        '<meta name="dtb:maxPageNumber" content="0"/>',
        "</head>",
        f"<docTitle><text>{escape_text(m.title)}</text></docTitle>",
        "<navMap>",
        *points(pkg.toc),
        "</navMap>",
        "</ncx>",
    ]
    return "\n".join(lines) + "\n"


def fixed_page_xhtml(
    *, title: str, lang: str, label: str, image_name: str, width: int, height: int
) -> str:
    """Genera el XHTML de una página del modo fijo (una imagen a pantalla completa)."""
    lang_a = escape_attr(lang)
    return (
        "\n".join(
            [
                XML_DECL,
                "<!DOCTYPE html>",
                XHTML_OPEN.format(lang=lang_a),
                "<head>",
                '<meta charset="UTF-8"/>',
                f"<title>{escape_text(title)} - {escape_text(label)}</title>",
                f'<meta name="viewport" content="width={width}, height={height}"/>',
                '<link rel="stylesheet" type="text/css" href="../css/fixed.css"/>',
                "</head>",
                "<body>",
                f'<div class="page"><img src="../images/{escape_attr(image_name)}" width="{width}" '
                f'height="{height}" alt="{escape_attr(label)}"/></div>',
                "</body>",
                "</html>",
            ]
        )
        + "\n"
    )


def reflow_doc_xhtml(*, title: str, lang: str, body: str) -> str:
    """Genera un documento XHTML del modo fluido con el ``body`` ya escapado."""
    lang_a = escape_attr(lang)
    return (
        "\n".join(
            [
                XML_DECL,
                "<!DOCTYPE html>",
                XHTML_OPEN.format(lang=lang_a),
                "<head>",
                '<meta charset="UTF-8"/>',
                f"<title>{escape_text(title)}</title>",
                '<link rel="stylesheet" type="text/css" href="../css/book.css"/>',
                "</head>",
                "<body>",
                body,
                "</body>",
                "</html>",
            ]
        )
        + "\n"
    )


def cover_body() -> str:
    """Genera el ``<body>`` de la portada del modo fluido."""
    return '<div class="cover"><img src="../images/cover.jpg" alt="Portada"/></div>'
