"""Pruebas del escritor de EPUB (pdf2epub.epub.writer)."""

from __future__ import annotations

import dataclasses
import zipfile
from pathlib import Path

import pytest

from epub_asserts import assert_epub_structure, nav_links, open_epub, opf_items, opf_meta, opf_spine
from epub_samples import sample_fixed_package, sample_reflow_package
from pdf2epub.epub.model import Resource, SpineItem
from pdf2epub.epub.writer import check_package, write_epub

FIRST_FIVE_ENTRIES = (
    "mimetype",
    "META-INF/container.xml",
    "OEBPS/content.opf",
    "OEBPS/nav.xhtml",
    "OEBPS/toc.ncx",
)


def _opf_root_attrib(view, tag: str) -> dict[str, str]:
    """Devuelve los atributos de un elemento directo del OPF, p. ej. ``spine``."""
    root = view.xml("OEBPS/content.opf")
    elem = root.find(f"{{http://www.idpf.org/2007/opf}}{tag}")
    assert elem is not None, f"falta el elemento <{tag}> en el OPF"
    return dict(elem.attrib)


def test_write_epub_fixed_structure(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    out = tmp_path / "out" / "fijo.epub"
    size = write_epub(pkg, out)

    assert size == out.stat().st_size
    assert not list(tmp_path.rglob("*.tmp"))

    view = open_epub(out)
    assert_epub_structure(view)
    assert view.names[:5] == list(FIRST_FIVE_ENTRIES)


def test_write_epub_reflow_structure(tmp_path: Path) -> None:
    pkg = sample_reflow_package(tmp_path)
    out = tmp_path / "out" / "fluido.epub"
    size = write_epub(pkg, out)

    assert size == out.stat().st_size
    assert not list(tmp_path.rglob("*.tmp"))

    view = open_epub(out)
    assert_epub_structure(view)
    assert view.names[:5] == list(FIRST_FIVE_ENTRIES)


def test_fixed_package_metadata_and_spine(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    out = tmp_path / "fijo.epub"
    write_epub(pkg, out)
    view = open_epub(out)

    meta = opf_meta(view)
    assert meta["property:rendition:layout"] == ["pre-paginated"]
    assert meta["name:book-type"] == ["comic"]
    assert meta["name:original-resolution"] == ["200x300"]

    spine_attrib = _opf_root_attrib(view, "spine")
    assert spine_attrib["page-progression-direction"] == "ltr"

    spine_items = opf_spine(view)
    properties = [item.get("properties") for item in spine_items]
    assert properties == ["page-spread-right", "page-spread-left", "page-spread-right"]


def test_reflow_package_metadata_and_toc(tmp_path: Path) -> None:
    pkg = sample_reflow_package(tmp_path)
    out = tmp_path / "fluido.epub"
    write_epub(pkg, out)
    view = open_epub(out)

    meta = opf_meta(view)
    assert "property:rendition:layout" not in meta

    links = nav_links(view)
    assert [depth for depth, _href, _text in links] == [1, 2, 1, 2]

    ncx_root = view.xml("OEBPS/toc.ncx")
    depth_elem = ncx_root.find(".//{http://www.daisy.org/z3986/2005/ncx/}meta[@name='dtb:depth']")
    assert depth_elem is not None
    assert depth_elem.attrib["content"] == "2"

    nav_points = ncx_root.findall(".//{http://www.daisy.org/z3986/2005/ncx/}navPoint")
    play_orders = sorted(int(np.attrib["playOrder"]) for np in nav_points)
    assert play_orders == [1, 2, 3, 4]


def test_title_with_special_chars_is_escaped_everywhere(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    weird_title = "Halo: \"Hidden\" & <Secret> 'Files'"
    pkg.meta = dataclasses.replace(pkg.meta, title=weird_title)
    out = tmp_path / "raro.epub"
    write_epub(pkg, out)
    view = open_epub(out)

    # El parseo ya falla si el escapado es incorrecto; además comprobamos el
    # contenido tal cual queda tras el "ida y vuelta" por XML.
    opf_root = view.xml("OEBPS/content.opf")
    title_elem = opf_root.find(".//{http://purl.org/dc/elements/1.1/}title")
    assert title_elem is not None
    assert title_elem.text == weird_title

    nav_root = view.xml("OEBPS/nav.xhtml")
    nav_title = nav_root.find(".//{http://www.w3.org/1999/xhtml}title")
    assert nav_title is not None
    assert nav_title.text == weird_title

    ncx_root = view.xml("OEBPS/toc.ncx")
    doc_title = ncx_root.find(
        ".//{http://www.daisy.org/z3986/2005/ncx/}docTitle/"
        "{http://www.daisy.org/z3986/2005/ncx/}text"
    )
    assert doc_title is not None
    assert doc_title.text == weird_title


def test_check_package_duplicate_id(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    duplicate = dataclasses.replace(pkg.resources[0], href="css/otro.css")
    pkg.resources.append(duplicate)
    with pytest.raises(ValueError):
        check_package(pkg)


def test_check_package_missing_idref(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    pkg.spine.append(SpineItem("idref-inexistente"))
    with pytest.raises(ValueError):
        check_package(pkg)


def test_check_package_missing_cover_image_id(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    pkg.cover_image_id = "no-existe"
    with pytest.raises(ValueError):
        check_package(pkg)


def test_check_package_empty_toc(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    pkg.toc = []
    with pytest.raises(ValueError):
        check_package(pkg)


def test_check_package_empty_landmarks(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    pkg.landmarks = []
    with pytest.raises(ValueError):
        check_package(pkg)


def test_check_package_fixed_without_original_resolution(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    pkg.original_resolution = None
    with pytest.raises(ValueError):
        check_package(pkg)


def test_check_package_empty_spine(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    pkg.spine = []
    with pytest.raises(ValueError):
        check_package(pkg)


def test_check_package_resource_with_both_data_and_source(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    bad = Resource("bad", "images/bad.jpg", "image/jpeg", data=b"x", source_path=tmp_path / "x.jpg")
    pkg.resources.append(bad)
    with pytest.raises(ValueError):
        check_package(pkg)


def test_check_package_resource_with_neither_data_nor_source(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    bad = Resource("bad", "images/bad.jpg", "image/jpeg")
    pkg.resources.append(bad)
    with pytest.raises(ValueError):
        check_package(pkg)


def test_write_epub_leaves_no_tmp_or_epub_on_failure(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    # El primer recurso de imagen con source_path apunta a un archivo inexistente.
    broken_idx = next(i for i, r in enumerate(pkg.resources) if r.id == "img-p0002")
    pkg.resources[broken_idx] = dataclasses.replace(
        pkg.resources[broken_idx], source_path=tmp_path / "no-existe.jpg"
    )
    out = tmp_path / "out" / "roto.epub"

    with pytest.raises(OSError):
        write_epub(pkg, out)

    assert not out.exists()
    assert not out.with_name(out.name + ".tmp").exists()


def test_write_epub_leaves_no_tmp_when_out_path_is_existing_dir(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    out = tmp_path / "out" / "carpeta.epub"
    out.mkdir(parents=True)

    with pytest.raises(OSError):
        write_epub(pkg, out)

    assert out.is_dir()
    assert not out.with_name(out.name + ".tmp").exists()


@pytest.mark.epubcheck
def test_epubcheck_fixed_sample(tmp_path: Path, epubcheck) -> None:
    pkg = sample_fixed_package(tmp_path)
    out = tmp_path / "fijo.epub"
    write_epub(pkg, out)
    result = epubcheck(out)
    assert result is not None
    assert result.ok and result.warnings == 0, result.messages


@pytest.mark.epubcheck
def test_epubcheck_reflow_sample(tmp_path: Path, epubcheck) -> None:
    pkg = sample_reflow_package(tmp_path)
    out = tmp_path / "fluido.epub"
    write_epub(pkg, out)
    result = epubcheck(out)
    assert result is not None
    assert result.ok and result.warnings == 0, result.messages


@pytest.mark.epubcheck
def test_epubcheck_detects_missing_image(tmp_path: Path, epubcheck) -> None:
    pkg = sample_reflow_package(tmp_path)
    good = tmp_path / "fluido.epub"
    write_epub(pkg, good)

    broken = tmp_path / "roto.epub"
    with zipfile.ZipFile(good) as src, zipfile.ZipFile(broken, "w") as dst:
        for item in src.infolist():
            if item.filename == "OEBPS/images/i0001_01.jpg":
                continue
            dst.writestr(item, src.read(item.filename))

    result = epubcheck(broken)
    assert result is not None
    assert result.errors >= 1
    assert any("RSC-001" in m for m in result.messages)


def test_opf_items_includes_all_resources(tmp_path: Path) -> None:
    pkg = sample_fixed_package(tmp_path)
    out = tmp_path / "fijo.epub"
    write_epub(pkg, out)
    view = open_epub(out)
    items = opf_items(view)
    for resource in pkg.resources:
        assert items[resource.id]["href"] == resource.href
