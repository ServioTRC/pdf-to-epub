"""Pruebas del pipeline del EPUB fijo (tarea 9; §5.14 de design.md)."""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from epub_asserts import assert_epub_structure, open_epub, opf_items, opf_meta
from pdf2epub import metadata, pdfinfo
from pdf2epub.epub.model import BookMeta
from pdf2epub.fixed.pipeline import (
    PageImage,
    build_fixed_package,
    convert_fixed,
    part_output_path,
    render_pages,
)
from pdf2epub.options import Options
from pdf2epub.progress import Progress
from pdf_factory import make_comic_pdf, make_jpeg

_META = BookMeta(
    title="Libro de prueba",
    authors=(),
    language="es",
    identifier="urn:uuid:11111111-1111-1111-1111-111111111111",
    modified="2026-01-01T00:00:00Z",
)


def _options(**overrides: object) -> Options:
    base: dict[str, object] = {"box_width": 300, "box_height": 460, "jobs": 1, "max_part_bytes": 0}
    base.update(overrides)
    return Options(**base)  # type: ignore[arg-type]


def _meta_for(pdf_path: Path, options: Options) -> BookMeta:
    """Construye los metadatos reales de un PDF sintético, como lo haría la CLI."""
    doc = pdfinfo.open_pdf(pdf_path)
    try:
        sample = pdfinfo.sample_text(doc, [0])
        return metadata.build_meta(pdf_path, doc.metadata or {}, options, sample)
    finally:
        doc.close()


def _fake_pages(
    img_dir: Path,
    indices: list[int],
    sizes: dict[int, tuple[int, int]] | None = None,
) -> list[PageImage]:
    """Crea páginas falsas con un JPEG real en disco (para probar ``build_fixed_package``)."""
    img_dir.mkdir(parents=True, exist_ok=True)
    pages = []
    for idx in indices:
        n = idx + 1
        width, height = (sizes or {}).get(idx, (200, 300))
        filename = f"p{n:04d}.jpg"
        data = make_jpeg(width, height, ((30 * n) % 256, 40, 60))
        (img_dir / filename).write_bytes(data)
        pages.append(
            PageImage(
                index=idx,
                label=str(n),
                filename=filename,
                width=width,
                height=height,
                size=len(data),
            )
        )
    return pages


# --- part_output_path --------------------------------------------------------------


def test_part_output_path_single_part():
    assert part_output_path(Path("/x/libro.epub"), 1, 1) == Path("/x/libro.epub")


def test_part_output_path_multiple_parts():
    assert part_output_path(Path("/x/libro.epub"), 2, 3) == Path("/x/libro_parte2de3.epub")


# --- build_fixed_package -------------------------------------------------------------


def test_build_fixed_package_single_part(tmp_path):
    img_dir = tmp_path / "images"
    sizes = {0: (200, 300), 1: (210, 300), 2: (200, 310), 3: (200, 300)}
    pages = _fake_pages(img_dir, [0, 1, 2, 3], sizes)

    pkg = build_fixed_package(
        _META, pages, img_dir, part=1, parts=1, cover=pages[0], outline_entries=[]
    )

    ids = [r.id for r in pkg.resources]
    assert ids == [
        "css",
        "cover-image",
        "page-p0001",
        "img-p0002",
        "page-p0002",
        "img-p0003",
        "page-p0003",
        "img-p0004",
        "page-p0004",
    ]
    assert [s.properties for s in pkg.spine] == [
        "page-spread-right",
        "page-spread-left",
        "page-spread-right",
        "page-spread-left",
    ]
    assert [(e.title, e.href) for e in pkg.toc] == [
        ("Portada", "text/p0001.xhtml"),
        ("Inicio", "text/p0002.xhtml"),
    ]
    assert pkg.page_list == [
        ("1", "text/p0001.xhtml"),
        ("2", "text/p0002.xhtml"),
        ("3", "text/p0003.xhtml"),
        ("4", "text/p0004.xhtml"),
    ]
    assert pkg.original_resolution == (210, 310)
    assert pkg.cover_image_id == "cover-image"
    assert pkg.layout == "fixed"


def test_build_fixed_package_part_2_of_2(tmp_path):
    img_dir = tmp_path / "images"
    pages_all = _fake_pages(img_dir, [0, 1, 2, 3])
    cover = pages_all[0]
    part_pages = pages_all[2:4]

    pkg = build_fixed_package(
        _META, part_pages, img_dir, part=2, parts=2, cover=cover, outline_entries=[]
    )

    cover_resource = next(r for r in pkg.resources if r.id == "cover-image")
    assert cover_resource.href == "images/p0001.jpg"
    spine_idrefs = {s.idref for s in pkg.spine}
    assert "cover-image" not in spine_idrefs

    assert pkg.toc[0].title == "Parte 2 de 2"
    assert pkg.toc[0].href == "text/p0003.xhtml"

    assert [lm.epub_type for lm in pkg.landmarks] == ["bodymatter"]


def test_build_fixed_package_toc_from_outline(tmp_path):
    img_dir = tmp_path / "images"
    pages = _fake_pages(img_dir, [0, 1, 2, 3, 4, 5])
    outline_entries = [(1, "Capítulo 1", 0), (1, "Capítulo 2", 2), (2, "Escena", 3)]

    pkg = build_fixed_package(
        _META, pages, img_dir, part=1, parts=1, cover=pages[0], outline_entries=outline_entries
    )

    assert len(pkg.toc) == 2
    assert pkg.toc[0].title == "Capítulo 1"
    assert pkg.toc[0].href == "text/p0001.xhtml"
    assert pkg.toc[1].title == "Capítulo 2"
    assert pkg.toc[1].href == "text/p0003.xhtml"
    assert len(pkg.toc[1].children) == 1
    assert pkg.toc[1].children[0].title == "Escena"
    assert pkg.toc[1].children[0].href == "text/p0004.xhtml"


# --- render_pages: error de una página --------------------------------------------


def test_render_pages_wraps_errors_as_pdf2epub_error(tmp_path, monkeypatch):
    import pdf2epub.fixed.pipeline as pipeline_module

    pdf_path = tmp_path / "comic.pdf"
    make_comic_pdf(pdf_path, n_pages=2)

    def _boom(*_args, **_kwargs):
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(pipeline_module, "render_page", _boom)

    from pdf2epub.errors import Pdf2EpubError

    with pytest.raises(Pdf2EpubError, match="página 1"):
        render_pages(
            pdf_path, [0, 1], tmp_path / "images", _options(jobs=1), Progress(enabled=False)
        )


# --- convert_fixed --------------------------------------------------------------------


@pytest.mark.parametrize("jobs", [1, 2])
def test_convert_fixed_comic(tmp_path, jobs):
    pdf_path = tmp_path / "comic.pdf"
    make_comic_pdf(pdf_path, n_pages=6)
    options = _options(jobs=jobs)
    meta = _meta_for(pdf_path, options)
    out_path = tmp_path / "out" / "comic.epub"

    result = convert_fixed(pdf_path, out_path, options, meta, Progress(enabled=False))

    assert result == [out_path]
    view = open_epub(out_path)
    assert_epub_structure(view)

    items = opf_items(view)
    page_ids = [i for i in items if i.startswith("page-p")]
    assert len(page_ids) == 6

    for n in range(1, 7):
        xhtml = view.text(f"OEBPS/text/p{n:04d}.xhtml")
        match = re.search(r"width=(\d+), height=(\d+)", xhtml)
        assert match is not None
        viewport_w, viewport_h = int(match.group(1)), int(match.group(2))

        img_bytes = view.read(f"OEBPS/images/p{n:04d}.jpg")
        with Image.open(BytesIO(img_bytes)) as img:
            assert img.size == (viewport_w, viewport_h)

        assert viewport_w <= 300
        assert viewport_h <= 460


def test_convert_fixed_pages_spec(tmp_path):
    pdf_path = tmp_path / "comic.pdf"
    make_comic_pdf(pdf_path, n_pages=6)
    options = _options(pages_spec="2-4")
    meta = _meta_for(pdf_path, options)
    out_path = tmp_path / "out" / "comic.epub"

    result = convert_fixed(pdf_path, out_path, options, meta, Progress(enabled=False))

    view = open_epub(result[0])
    items = opf_items(view)
    page_ids = [i for i in items if i.startswith("page-p")]
    assert len(page_ids) == 3
    assert items["cover-image"]["href"] == "images/p0002.jpg"


def test_convert_fixed_grayscale(tmp_path):
    pdf_path = tmp_path / "comic.pdf"
    make_comic_pdf(pdf_path, n_pages=2)
    options = _options(grayscale=True)
    meta = _meta_for(pdf_path, options)
    out_path = tmp_path / "out" / "comic.epub"

    result = convert_fixed(pdf_path, out_path, options, meta, Progress(enabled=False))

    view = open_epub(result[0])
    img_bytes = view.read("OEBPS/images/p0001.jpg")
    with Image.open(BytesIO(img_bytes)) as img:
        assert img.mode == "L"


def _convert_fixed_parts(tmp_path):
    """Auxiliar común: convierte un cómic de 6 páginas en 1 y en varias partes."""
    pdf_path = tmp_path / "comic.pdf"
    make_comic_pdf(pdf_path, n_pages=6)
    options_single = _options(max_part_bytes=0)
    meta = _meta_for(pdf_path, options_single)

    out_single = tmp_path / "single" / "comic.epub"
    result_single = convert_fixed(
        pdf_path, out_single, options_single, meta, Progress(enabled=False)
    )
    assert len(result_single) == 1
    size_single = result_single[0].stat().st_size

    budget = size_single // 2 + 20_000
    options_multi = _options(max_part_bytes=budget)
    out_multi = tmp_path / "multi" / "comic.epub"
    result_multi = convert_fixed(pdf_path, out_multi, options_multi, meta, Progress(enabled=False))

    return result_single, result_multi, budget


def test_convert_fixed_parts(tmp_path):
    result_single, result_multi, budget = _convert_fixed_parts(tmp_path)

    assert len(result_multi) >= 2
    seen_pages: set[int] = set()
    n = len(result_multi)
    for i, part_path in enumerate(result_multi, start=1):
        assert part_path.name == f"comic_parte{i}de{n}.epub"
        assert part_path.stat().st_size <= budget

        view = open_epub(part_path)
        items = opf_items(view)
        page_numbers = {int(pid[len("page-p") :]) for pid in items if pid.startswith("page-p")}
        assert not (page_numbers & seen_pages)
        seen_pages |= page_numbers

        title = opf_meta(view)["dc:title"][0]
        assert title.endswith(f"(parte {i} de {n})")
        assert "cover-image" in items

    assert seen_pages == {1, 2, 3, 4, 5, 6}
    assert result_single[0].stat().st_size > 0


def test_convert_fixed_parts_cleans_up_on_write_failure(tmp_path, monkeypatch):
    """Si falla la escritura de la parte 2, no debe quedar ningún EPUB a medias."""
    import pdf2epub.fixed.pipeline as pipeline_module

    pdf_path = tmp_path / "comic.pdf"
    make_comic_pdf(pdf_path, n_pages=6)
    options_single = _options(max_part_bytes=0)
    meta = _meta_for(pdf_path, options_single)

    out_single = tmp_path / "single" / "comic.epub"
    result_single = convert_fixed(
        pdf_path, out_single, options_single, meta, Progress(enabled=False)
    )
    size_single = result_single[0].stat().st_size
    budget = size_single // 2 + 20_000

    real_write_epub = pipeline_module.write_epub
    calls = {"n": 0}

    def _write_epub_fail_second(pkg, out_part):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("fallo simulado al escribir la parte 2")
        return real_write_epub(pkg, out_part)

    monkeypatch.setattr(pipeline_module, "write_epub", _write_epub_fail_second)

    options_multi = _options(max_part_bytes=budget)
    out_dir = tmp_path / "multi"
    out_multi = out_dir / "comic.epub"

    with pytest.raises(RuntimeError, match="fallo simulado"):
        convert_fixed(pdf_path, out_multi, options_multi, meta, Progress(enabled=False))

    assert list(out_dir.glob("*_parte*de*.epub")) == []


def test_render_pages_multiprocess_page_error(tmp_path):
    """Con jobs=2, una página fuera de rango debe convertirse en Pdf2EpubError."""
    from pdf2epub.errors import Pdf2EpubError

    pdf_path = tmp_path / "comic.pdf"
    make_comic_pdf(pdf_path, n_pages=2)

    with pytest.raises(Pdf2EpubError):
        render_pages(
            pdf_path,
            [0, 99],
            tmp_path / "images",
            _options(jobs=2),
            Progress(enabled=False),
        )


@pytest.mark.epubcheck
def test_convert_fixed_comic_epubcheck(tmp_path, epubcheck):
    pdf_path = tmp_path / "comic.pdf"
    make_comic_pdf(pdf_path, n_pages=6)
    options = _options()
    meta = _meta_for(pdf_path, options)
    out_path = tmp_path / "out" / "comic.epub"

    result = convert_fixed(pdf_path, out_path, options, meta, Progress(enabled=False))

    check = epubcheck(result[0])
    assert check.ok and check.warnings == 0, check.messages


@pytest.mark.epubcheck
def test_convert_fixed_parts_epubcheck(tmp_path, epubcheck):
    _result_single, result_multi, _budget = _convert_fixed_parts(tmp_path)

    for part_path in result_multi:
        check = epubcheck(part_path)
        assert check.ok and check.warnings == 0, check.messages
