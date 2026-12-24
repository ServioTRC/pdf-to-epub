"""Pruebas de `pdf2epub.reflow.render` (tarea 15, §5.20 y §6.10 de design.md)."""

from __future__ import annotations

from pdf2epub.reflow.ir import Block, Chapter, Run
from pdf2epub.reflow.render import (
    MAX_XHTML_BYTES,
    XhtmlFile,
    block_to_html,
    build_toc,
    chapter_files,
    render_blocks,
    runs_to_html,
)


def P(text: str, size: int = 100) -> Block:
    """Crea un bloque párrafo de prueba, repitiendo ``text`` hasta ``size`` caracteres."""
    repeated = (text * (size // len(text) + 1))[:size]
    return Block(kind="paragraph", page=0, bbox=(0.0, 0.0, 300.0, 12.0), runs=[Run(repeated)])


def H(text: str, level: int, anchor: str | None = None) -> Block:
    """Crea un bloque título de prueba, con el nivel y el anchor ya fijados."""
    block = Block(kind="heading", page=0, bbox=(0.0, 0.0, 300.0, 20.0), runs=[Run(text)])
    block.level = level
    block.anchor = anchor
    return block


# --- runs_to_html --------------------------------------------------------------------------


def test_runs_to_html_estilos() -> None:
    runs = [
        Run("a<b"),
        Run("c", bold=True),
        Run("d", italic=True),
        Run("e", bold=True, italic=True),
    ]
    assert runs_to_html(runs) == "a&lt;b<strong>c</strong><em>d</em><strong><em>e</em></strong>"


# --- block_to_html -------------------------------------------------------------------------


def test_block_to_html_heading_nivel_alto_se_acota_a_h4() -> None:
    block = H("Título", level=6, anchor="h0001")
    html = block_to_html(block)
    assert html == '<h4 id="h0001">Título</h4>'


def test_block_to_html_figura_con_leyenda() -> None:
    block = Block(
        kind="figure",
        page=0,
        bbox=(0.0, 0.0, 10.0, 10.0),
        image="i0001_01.jpg",
        caption=[Run("Pie de foto")],
    )
    html = block_to_html(block)
    assert "<figcaption>" in html
    assert "Pie de foto" in html
    assert '<img src="../images/i0001_01.jpg" alt=""/>' in html


def test_block_to_html_tabla_con_salto_de_linea() -> None:
    block = Block(kind="table", page=0, bbox=(0.0, 0.0, 10.0, 10.0), rows=[["x\ny", "z"]])
    html = block_to_html(block)
    assert "x<br/>y" in html
    assert html.count("<td>") == 2


def test_block_to_html_parrafo_caption_note_label() -> None:
    assert block_to_html(P("hola", size=4)) == "<p>hola</p>"
    caption = Block(kind="caption", page=0, bbox=(0, 0, 1, 1), runs=[Run("leyenda")])
    assert block_to_html(caption) == '<p class="caption">leyenda</p>'
    note = Block(kind="note", page=0, bbox=(0, 0, 1, 1), runs=[Run("nota")])
    assert block_to_html(note) == '<p class="note">nota</p>'
    label = Block(kind="label", page=0, bbox=(0, 0, 1, 1), runs=[Run("etiqueta")])
    assert block_to_html(label) == '<p class="label">etiqueta</p>'


# --- render_blocks -------------------------------------------------------------------------


def test_render_blocks_agrupa_list_items() -> None:
    items = [
        Block(kind="list_item", page=0, bbox=(0, 0, 1, 1), runs=[Run("uno")]),
        Block(kind="list_item", page=0, bbox=(0, 0, 1, 1), runs=[Run("dos")]),
        Block(kind="list_item", page=0, bbox=(0, 0, 1, 1), runs=[Run("tres")]),
    ]
    out = render_blocks(items)
    assert len(out) == 1
    frag, anchor = out[0]
    assert frag == "<ul><li>uno</li><li>dos</li><li>tres</li></ul>"
    assert anchor is None


def test_render_blocks_heading_devuelve_su_anchor() -> None:
    heading = H("Título", level=2, anchor="h0005")
    out = render_blocks([heading])
    assert len(out) == 1
    frag, anchor = out[0]
    assert anchor == "h0005"
    assert "Título" in frag


# --- chapter_files (§6.10) ------------------------------------------------------------------


def test_chapter_files_un_capitulo_pequeno_cabe_en_un_archivo() -> None:
    chapter = Chapter("Capítulo único", [P("hola ", size=20)], generated_heading=True)
    chapter.anchor = "h0001"
    files = chapter_files([chapter])
    assert len(files) == 1
    assert files[0].name == "c0001.xhtml"
    assert files[0].title == "Capítulo único"
    assert files[0].anchors == ["h0001"]
    assert "<h1" in files[0].body


def test_chapter_files_divide_capitulo_grande() -> None:
    chapter = Chapter(
        "Capítulo grande", [P("x", size=100) for _ in range(30)], generated_heading=False
    )
    files = chapter_files([chapter], max_bytes=2_000)

    assert len(files) > 1
    names = [f.name for f in files]
    assert names[0] == "c0001.xhtml"
    assert names[1:] == [f"c0001-{m}.xhtml" for m in range(2, len(files) + 1)]
    for f in files:
        assert len(f.body.encode("utf-8")) + 600 <= 2_000 or f.body.count("<p>") == 1


def test_chapter_files_anchors_en_el_archivo_correcto() -> None:
    blocks = [
        H("T1", level=1, anchor="h0001"),
        P("relleno ", size=2_500),
        H("T2", level=2, anchor="h0002"),
        P("más relleno ", size=200),
    ]
    chapter = Chapter("Capítulo con títulos", blocks, generated_heading=False)
    files = chapter_files([chapter], max_bytes=2_000)

    assert len(files) >= 2
    all_anchors = [a for f in files for a in f.anchors]
    assert all_anchors == ["h0001", "h0002"]
    first_file_with_h1 = next(f for f in files if "h0001" in f.anchors)
    assert "T1" in first_file_with_h1.body
    second_file_with_h2 = next(f for f in files if "h0002" in f.anchors)
    assert "T2" in second_file_with_h2.body


def test_chapter_files_fragmento_enorme_va_solo() -> None:
    chapter = Chapter(
        "Capítulo",
        [P("intro ", size=10), P("gigante ", size=MAX_XHTML_BYTES), P("final ", size=10)],
        generated_heading=False,
    )
    files = chapter_files([chapter])
    assert len(files) == 3


# --- build_toc -------------------------------------------------------------------------------


def test_build_toc_hrefs_con_anchor_y_solo_hijos_de_nivel_2() -> None:
    h1 = H("Capítulo 1", level=1, anchor="h0001")
    h2 = H("Sección 1.1", level=2, anchor="h0002")
    h3 = H("Subapartado", level=3, anchor="h0003")
    chapter = Chapter("Capítulo 1", [h1, h2, h3], generated_heading=False)
    chapter.anchor = "h0001"

    files = [
        XhtmlFile(
            name="c0001.xhtml",
            title="Capítulo 1",
            body="...",
            anchors=["h0001", "h0002", "h0003"],
        )
    ]

    toc = build_toc([chapter], files)
    assert len(toc) == 1
    assert toc[0].title == "Capítulo 1"
    assert toc[0].href == "text/c0001.xhtml#h0001"
    assert len(toc[0].children) == 1
    assert toc[0].children[0].title == "Sección 1.1"
    assert toc[0].children[0].href == "text/c0001.xhtml#h0002"


def test_build_toc_sin_nivel_2_usa_el_nivel_mas_alto_del_capitulo() -> None:
    """Un capítulo sin títulos de nivel 2 lleva como hijos los del nivel siguiente."""
    h1 = H("Capítulo 1", level=1, anchor="h0001")
    h3a = H("Entrada A", level=3, anchor="h0002")
    h4 = H("Detalle", level=4, anchor="h0003")
    h3b = H("Entrada B", level=3, anchor="h0004")
    chapter = Chapter("Capítulo 1", [h1, h3a, h4, h3b], generated_heading=False)
    chapter.anchor = "h0001"
    files = [
        XhtmlFile(
            name="c0001.xhtml",
            title="Capítulo 1",
            body="...",
            anchors=["h0001", "h0002", "h0003", "h0004"],
        )
    ]

    toc = build_toc([chapter], files)
    assert [c.title for c in toc[0].children] == ["Entrada A", "Entrada B"]
    assert [c.href for c in toc[0].children] == [
        "text/c0001.xhtml#h0002",
        "text/c0001.xhtml#h0004",
    ]


def test_build_toc_capitulo_sin_subtitulos_no_tiene_hijos() -> None:
    chapter = Chapter("Inicio", [], generated_heading=True)
    chapter.anchor = "h0001"
    files = [XhtmlFile(name="c0001.xhtml", title="Inicio", body="...", anchors=["h0001"])]
    assert build_toc([chapter], files)[0].children == []
