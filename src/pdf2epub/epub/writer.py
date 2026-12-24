"""Escritor de EPUB: valida un paquete y lo serializa a un .epub (§5.11, §7.1).

El EPUB se escribe primero en un archivo temporal y se renombra al final,
de modo que una conversión interrumpida nunca deja un .epub a medias.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from pdf2epub.epub.model import EpubPackage
from pdf2epub.epub.templates import container_xml, nav_xhtml, package_opf, toc_ncx

MIMETYPE = b"application/epub+zip"


def check_package(pkg: EpubPackage) -> None:
    """Comprueba la coherencia interna del paquete antes de escribirlo.

    Lanza ``ValueError`` con un mensaje claro ante cualquier inconsistencia
    (ids o hrefs repetidos, referencias a ids inexistentes, listas
    obligatorias vacías, recursos mal formados o resolución original
    ausente en modo fijo).
    """
    seen_ids: set[str] = {"nav", "ncx"}
    for r in pkg.resources:
        if r.id in seen_ids:
            raise ValueError(f"id de recurso repetido (o reservado): '{r.id}'")
        seen_ids.add(r.id)
        if (r.data is None) == (r.source_path is None):
            raise ValueError(
                f"el recurso '{r.id}' debe tener exactamente uno de 'data' o 'source_path'"
            )

    seen_hrefs: set[str] = set()
    for r in pkg.resources:
        if r.href in seen_hrefs:
            raise ValueError(f"href de recurso repetido: '{r.href}'")
        seen_hrefs.add(r.href)

    if not pkg.spine:
        raise ValueError("el spine está vacío")
    for s in pkg.spine:
        if s.idref not in seen_ids:
            raise ValueError(f"el spine referencia un idref inexistente: '{s.idref}'")

    if pkg.cover_image_id is not None and pkg.cover_image_id not in seen_ids:
        raise ValueError(f"cover_image_id no existe entre los recursos: '{pkg.cover_image_id}'")

    if not pkg.toc:
        raise ValueError("el índice (toc) está vacío")
    if not pkg.landmarks:
        raise ValueError("los landmarks están vacíos")

    if pkg.layout == "fixed" and pkg.original_resolution is None:
        raise ValueError("un paquete 'fixed' necesita 'original_resolution'")


def write_epub(pkg: EpubPackage, out_path: Path) -> int:
    """Valida y escribe el paquete como un EPUB en ``out_path``.

    Escribe primero en ``<out_path>.tmp`` y renombra al terminar; si algo
    falla (incluido ``KeyboardInterrupt``), borra el temporal y relanza la
    excepción. Devuelve el tamaño en bytes del archivo escrito.
    """
    check_package(pkg)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(out_path.name + ".tmp")

    try:
        with zipfile.ZipFile(
            tmp_path, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True
        ) as zf:
            zf.writestr(zipfile.ZipInfo("mimetype"), MIMETYPE, compress_type=zipfile.ZIP_STORED)
            zf.writestr("META-INF/container.xml", container_xml())
            zf.writestr("OEBPS/content.opf", package_opf(pkg))
            zf.writestr("OEBPS/nav.xhtml", nav_xhtml(pkg))
            zf.writestr("OEBPS/toc.ncx", toc_ncx(pkg))
            for r in pkg.resources:
                arcname = "OEBPS/" + r.href
                compress_type = zipfile.ZIP_DEFLATED if r.compress else zipfile.ZIP_STORED
                if r.data is not None:
                    zf.writestr(zipfile.ZipInfo(arcname), r.data, compress_type=compress_type)
                else:
                    zf.write(r.source_path, arcname, compress_type=compress_type)
        tmp_path.replace(out_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    return out_path.stat().st_size
