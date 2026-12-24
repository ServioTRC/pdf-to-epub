"""Utilidades para inspeccionar el contenido de un EPUB desde las pruebas.

No dependen del escritor real de ``pdf2epub.epub.writer``: trabajan sobre
cualquier archivo ``.epub`` (un zip), lo construya quien lo construya.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

OPF_NS = "http://www.idpf.org/2007/opf"
DC_NS = "http://purl.org/dc/elements/1.1/"
XHTML_NS = "http://www.w3.org/1999/xhtml"
OPS_NS = "http://www.idpf.org/2007/ops"

MIMETYPE = b"application/epub+zip"


@dataclass
class EpubView:
    """Vista de solo lectura sobre un EPUB ya escrito en disco."""

    path: Path
    names: list[str]

    def read(self, name: str) -> bytes:
        """Devuelve el contenido en bruto de una entrada del zip."""
        with zipfile.ZipFile(self.path) as zf:
            return zf.read(name)

    def text(self, name: str) -> str:
        """Devuelve el contenido de una entrada decodificado como UTF-8."""
        return self.read(name).decode("utf-8")

    def xml(self, name: str) -> ET.Element:
        """Analiza una entrada como XML; lanza si no está bien formado."""
        return ET.fromstring(self.read(name))

    def _zipinfo(self, name: str) -> zipfile.ZipInfo:
        with zipfile.ZipFile(self.path) as zf:
            return zf.getinfo(name)


def open_epub(path: Path) -> EpubView:
    """Abre un EPUB y devuelve una vista con el orden de sus entradas."""
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
    return EpubView(path=path, names=names)


def assert_epub_structure(view: EpubView) -> None:
    """Comprueba la estructura mínima de un EPUB 3 válido."""
    assert view.names, "el EPUB está vacío"
    assert view.names[0] == "mimetype", (
        f"'mimetype' debe ser la primera entrada del zip, no {view.names[0]!r}"
    )
    mimetype_info = view._zipinfo("mimetype")
    assert mimetype_info.compress_type == zipfile.ZIP_STORED, (
        "'mimetype' debe guardarse sin comprimir (ZIP_STORED)"
    )
    assert view.read("mimetype") == MIMETYPE, (
        f"el contenido de 'mimetype' no es exacto: {view.read('mimetype')!r}"
    )

    for required in (
        "META-INF/container.xml",
        "OEBPS/content.opf",
        "OEBPS/nav.xhtml",
        "OEBPS/toc.ncx",
    ):
        assert required in view.names, f"falta la entrada obligatoria '{required}'"

    for name in view.names:
        if name.endswith((".xhtml", ".opf", ".ncx")):
            try:
                view.xml(name)
            except ET.ParseError as exc:
                raise AssertionError(f"'{name}' no es XML bien formado: {exc}") from exc

    items = opf_items(view)
    for item_id, attrs in items.items():
        href = attrs["href"]
        full_path = "OEBPS/" + href
        assert full_path in view.names, (
            f"el href '{href}' del item '{item_id}' del manifiesto no existe en el zip"
        )

    for itemref in opf_spine(view):
        idref = itemref["idref"]
        assert idref in items, f"el idref '{idref}' del spine no existe en el manifiesto"

    for name in view.names:
        if name.lower().endswith((".jpg", ".jpeg")):
            info = view._zipinfo(name)
            assert info.compress_type == zipfile.ZIP_STORED, (
                f"'{name}' es un JPEG y debería guardarse sin comprimir (ZIP_STORED)"
            )


def opf_items(view: EpubView) -> dict[str, dict[str, str]]:
    """Devuelve el manifiesto del OPF: id -> atributos del ``<item>``."""
    root = view.xml("OEBPS/content.opf")
    manifest = root.find(f"{{{OPF_NS}}}manifest")
    out: dict[str, dict[str, str]] = {}
    if manifest is None:
        return out
    for item in manifest.findall(f"{{{OPF_NS}}}item"):
        attrs = dict(item.attrib)
        out[attrs["id"]] = attrs
    return out


def opf_spine(view: EpubView) -> list[dict[str, str]]:
    """Devuelve los atributos de cada ``<itemref>`` del spine del OPF."""
    root = view.xml("OEBPS/content.opf")
    spine = root.find(f"{{{OPF_NS}}}spine")
    if spine is None:
        return []
    return [dict(itemref.attrib) for itemref in spine.findall(f"{{{OPF_NS}}}itemref")]


def opf_meta(view: EpubView) -> dict[str, list[str]]:
    """Devuelve la metadata del OPF indexada por tipo.

    Las claves son ``"dc:<elemento>"`` para los elementos Dublin Core,
    ``"property:<valor>"`` para ``<meta property="...">texto</meta>`` y
    ``"name:<valor>"`` para ``<meta name="..." content="..."/>``.
    """
    root = view.xml("OEBPS/content.opf")
    metadata = root.find(f"{{{OPF_NS}}}metadata")
    out: dict[str, list[str]] = {}
    if metadata is None:
        return out
    for child in metadata:
        tag = child.tag
        if tag.startswith(f"{{{DC_NS}}}"):
            local = tag.split("}", 1)[1]
            out.setdefault(f"dc:{local}", []).append(child.text or "")
        elif tag == f"{{{OPF_NS}}}meta":
            if "property" in child.attrib:
                out.setdefault(f"property:{child.attrib['property']}", []).append(child.text or "")
            elif "name" in child.attrib:
                out.setdefault(f"name:{child.attrib['name']}", []).append(
                    child.attrib.get("content", "")
                )
    return out


def _nav_toc_ol(view: EpubView) -> ET.Element | None:
    root = view.xml("OEBPS/nav.xhtml")
    type_attr = f"{{{OPS_NS}}}type"
    for nav in root.iter(f"{{{XHTML_NS}}}nav"):
        if nav.attrib.get(type_attr) == "toc":
            return nav.find(f"{{{XHTML_NS}}}ol")
    return None


def nav_links(view: EpubView) -> list[tuple[int, str, str]]:
    """Devuelve (profundidad, href, texto) de cada enlace del nav de TOC."""
    ol = _nav_toc_ol(view)
    out: list[tuple[int, str, str]] = []
    if ol is None:
        return out

    def walk(ol_elem: ET.Element, depth: int) -> None:
        for li in ol_elem.findall(f"{{{XHTML_NS}}}li"):
            a = li.find(f"{{{XHTML_NS}}}a")
            if a is not None:
                out.append((depth, a.attrib.get("href", ""), a.text or ""))
            child_ol = li.find(f"{{{XHTML_NS}}}ol")
            if child_ol is not None:
                walk(child_ol, depth + 1)

    walk(ol, 1)
    return out


def body_text(view: EpubView) -> str:
    """Devuelve el texto de todos los XHTML de ``text/`` en el orden del spine."""
    items = opf_items(view)
    spine = opf_spine(view)
    parts: list[str] = []
    for itemref in spine:
        idref = itemref["idref"]
        href = items[idref]["href"]
        if not href.startswith("text/"):
            continue
        xml_root = view.xml("OEBPS/" + href)
        body = xml_root.find(f"{{{XHTML_NS}}}body")
        if body is not None:
            parts.append("".join(body.itertext()))
    return "\n".join(parts)
