"""Pruebas de `pdf2epub.reflow.structure` (tarea 14, §6.7-§6.9, §6.11-§6.12)."""

from __future__ import annotations

from pathlib import Path

from pdf2epub.reflow.ir import Block, Run
from pdf2epub.reflow.structure import (
    CHAPTER_MIN_COUNT,
    FIGURE_LIKE,
    PAGES_PER_FALLBACK_CHAPTER,
    assign_anchors,
    assign_heading_levels,
    attach_captions,
    build_chapters,
    drop_decorative_figures,
    merge_paragraphs,
)
from pdf2epub.reflow.text import runs_text


def P(text: str, page: int = 0, size: float = 10.0) -> Block:
    """Crea un bloque párrafo de prueba."""
    return Block(
        kind="paragraph", page=page, bbox=(0.0, 0.0, 300.0, 12.0), size=size, runs=[Run(text)]
    )


def H(text: str, level: int, page: int = 0, size: float = 20.0) -> Block:
    """Crea un bloque título de prueba, con el nivel ya fijado."""
    block = Block(
        kind="heading", page=page, bbox=(0.0, 0.0, 300.0, 20.0), size=size, runs=[Run(text)]
    )
    block.level = level
    return block


def FIG(page: int = 0, image: str | None = "i0001_01.jpg", caption=None) -> Block:
    """Crea un bloque figura de prueba."""
    return Block(
        kind="figure", page=page, bbox=(0.0, 0.0, 100.0, 100.0), image=image, caption=caption
    )


def CAPTION(text: str, page: int = 0) -> Block:
    """Crea un bloque leyenda suelta de prueba."""
    return Block(kind="caption", page=page, bbox=(0.0, 0.0, 100.0, 10.0), runs=[Run(text)])


def _headings(size: float, count: int) -> list[Block]:
    """Crea `count` títulos del mismo tamaño, con textos distintos entre sí."""
    return [H(f"T{size}-{i}", level=0, size=size) for i in range(count)]


def test_constants() -> None:
    assert frozenset({"figure", "caption", "table", "note"}) == FIGURE_LIKE
    assert CHAPTER_MIN_COUNT == 3
    assert PAGES_PER_FALLBACK_CHAPTER == 20


# --- merge_paragraphs (§6.7) ---------------------------------------------------------------


def test_merge_paragraphs_sin_punto_final_se_une() -> None:
    blocks = [P("termina sin punto"), P("y sigue aquí.")]
    out = merge_paragraphs(blocks)
    assert len(out) == 1
    assert out[0].kind == "paragraph"
    assert runs_text(out[0].runs) == "termina sin punto y sigue aquí."


def test_merge_paragraphs_con_punto_no_se_une() -> None:
    blocks = [P("Fin."), P("otra")]
    out = merge_paragraphs(blocks)
    assert len(out) == 2
    assert runs_text(out[0].runs) == "Fin."
    assert runs_text(out[1].runs) == "otra"


def test_merge_paragraphs_guion_de_corte() -> None:
    blocks = [P("conver-"), P("sión.")]
    out = merge_paragraphs(blocks)
    assert len(out) == 1
    assert runs_text(out[0].runs) == "conversión."


def test_merge_paragraphs_figura_intermedia() -> None:
    fig = FIG()
    blocks = [P("a mitad"), fig, P("continúa.")]
    out = merge_paragraphs(blocks)
    assert len(out) == 2
    assert out[0].kind == "paragraph"
    assert runs_text(out[0].runs) == "a mitad continúa."
    assert out[1] is fig


def test_merge_paragraphs_heading_intermedio_no_une() -> None:
    heading = H("Un título", level=1)
    blocks = [P("a mitad"), heading, P("continúa.")]
    out = merge_paragraphs(blocks)
    assert len(out) == 3
    assert runs_text(out[0].runs) == "a mitad"
    assert out[1] is heading
    assert runs_text(out[2].runs) == "continúa."


def test_merge_paragraphs_mayuscula_no_une() -> None:
    blocks = [P("a mitad"), P("Mayúscula")]
    out = merge_paragraphs(blocks)
    assert len(out) == 2
    assert runs_text(out[0].runs) == "a mitad"
    assert runs_text(out[1].runs) == "Mayúscula"


# --- attach_captions (§6.11) ---------------------------------------------------------------


def test_attach_captions_figura_luego_leyenda() -> None:
    blocks = [FIG(page=0), CAPTION("leyenda", page=0)]
    out = attach_captions(blocks)
    assert len(out) == 1
    assert out[0].kind == "figure"
    assert out[0].caption is not None
    assert runs_text(out[0].caption) == "leyenda"


def test_attach_captions_leyenda_luego_figura() -> None:
    blocks = [CAPTION("leyenda", page=0), FIG(page=0)]
    out = attach_captions(blocks)
    assert len(out) == 1
    assert out[0].kind == "figure"
    assert out[0].caption is not None
    assert runs_text(out[0].caption) == "leyenda"


def test_attach_captions_otra_pagina_queda_suelta() -> None:
    blocks = [FIG(page=0), CAPTION("leyenda", page=1)]
    out = attach_captions(blocks)
    assert len(out) == 2
    assert out[0].kind == "figure"
    assert out[0].caption is None
    assert out[1].kind == "caption"


def test_attach_captions_figura_con_leyenda_no_recibe_otra() -> None:
    ya_tiene = [Run("ya tiene")]
    blocks = [FIG(page=0, caption=ya_tiene), CAPTION("otra", page=0)]
    out = attach_captions(blocks)
    assert len(out) == 2
    figure = next(b for b in out if b.kind == "figure")
    assert figure.caption is ya_tiene
    assert any(b.kind == "caption" for b in out)


# --- assign_heading_levels (§6.8) -----------------------------------------------------------


def test_assign_heading_levels_caso_1() -> None:
    blocks = _headings(22, 3) + _headings(14, 6) + [P("cuerpo", size=10.0)]
    assign_heading_levels(blocks)
    assert all(b.level == 1 for b in blocks if b.kind == "heading" and b.size == 22)
    assert all(b.level == 2 for b in blocks if b.kind == "heading" and b.size == 14)


def test_assign_heading_levels_caso_2() -> None:
    blocks = (
        _headings(33, 1)
        + _headings(17.5, 6)
        + _headings(10, 146)
        + _headings(9, 2)
        + [P("cuerpo", size=9.0)]
    )
    assign_heading_levels(blocks)
    assert all(b.level == 1 for b in blocks if b.kind == "heading" and b.size == 33)
    assert all(b.level == 1 for b in blocks if b.kind == "heading" and b.size == 17.5)
    assert all(b.level == 2 for b in blocks if b.kind == "heading" and b.size == 10)
    assert all(b.level == 3 for b in blocks if b.kind == "heading" and b.size == 9)


def test_assign_heading_levels_caso_3() -> None:
    blocks = _headings(20, 1) + [P("cuerpo", size=10.0)]
    assign_heading_levels(blocks)
    assert all(b.level == 1 for b in blocks if b.kind == "heading")


def test_assign_heading_levels_caso_4_todos_a_label() -> None:
    blocks = _headings(7, 5) + [P("cuerpo", size=9.0)]
    assign_heading_levels(blocks)
    labels = [b for b in blocks if b.size == 7]
    assert len(labels) == 5
    assert all(b.kind == "label" and b.level == 0 for b in labels)


# --- build_chapters (§6.9) --------------------------------------------------------------------


def test_build_chapters_modo_titulos() -> None:
    blocks = [
        P("intro"),
        H("Uno", level=1),
        P("a"),
        H("Sub", level=2),
        H("Dos", level=1),
        P("b"),
    ]
    chapters = build_chapters(blocks, [])
    assert [c.title for c in chapters] == ["Inicio", "Uno", "Dos"]
    assert chapters[0].generated_heading is True
    assert chapters[1].generated_heading is False
    assert chapters[2].generated_heading is False


def test_build_chapters_modo_marcadores_caso_1_titulos_duplicados() -> None:
    cap_a = H("Cap A", level=1, page=0)
    p0 = P("parrafo0", page=0)
    sub = H("Sub", level=2, page=1)
    p1 = P("parrafo1", page=1)
    cap_b = H("Cap B", level=1, page=2)
    p2 = P("parrafo2", page=2)
    p3 = P("parrafo3", page=3)
    blocks = [cap_a, p0, sub, p1, cap_b, p2, p3]
    outline = [(1, "Cap A", 0), (1, "Cap B", 2), (2, "x", 3)]

    chapters = build_chapters(blocks, outline)

    assert [c.title for c in chapters] == ["Cap A", "Cap B"]
    assert chapters[0].blocks == [p0, sub, p1]
    assert chapters[1].blocks == [p2, p3]
    assert sub.level == 2
    assert all(cap_a is not b and cap_b is not b for ch in chapters for b in ch.blocks)


def test_build_chapters_modo_marcadores_caso_2_titulo_no_duplicado() -> None:
    otro = H("Otro título", level=1, page=0)
    p0 = P("parrafo0", page=0)
    p1 = P("parrafo1", page=1)
    blocks = [p0, otro, p1]
    outline = [(1, "Cap A", 0), (1, "Cap B", 1)]

    chapters = build_chapters(blocks, outline)

    assert [c.title for c in chapters] == ["Cap A", "Cap B"]
    assert chapters[0].blocks == [p0, otro]
    assert chapters[1].blocks == [p1]
    assert otro.level == 2


def test_build_chapters_modo_marcadores_caso_3_capitulo_vacio() -> None:
    blocks_a = [P(f"p{i}", page=i) for i in range(5)]
    block_c = P("p6", page=6)
    blocks = [*blocks_a, block_c]
    outline = [(1, "A", 0), (1, "B", 5), (1, "C", 6)]

    chapters = build_chapters(blocks, outline)

    assert [c.title for c in chapters] == ["A", "B", "C"]
    assert chapters[0].blocks == blocks_a
    assert chapters[1].blocks == []
    assert chapters[2].blocks == [block_c]


def test_build_chapters_modo_marcadores_seleccion_pages_antepone_anterior() -> None:
    p5 = P("p5", page=5)
    p6 = P("p6", page=6)
    p7 = P("p7", page=7)
    p8 = P("p8", page=8)
    p9 = P("p9", page=9)
    blocks = [p5, p6, p7, p8, p9]
    outline = [(1, "A", 0), (1, "B", 7)]

    chapters = build_chapters(blocks, outline)

    assert [c.title for c in chapters] == ["A", "B"]
    assert chapters[0].blocks == [p5, p6]
    assert chapters[1].blocks == [p7, p8, p9]


def test_build_chapters_modo_marcadores_seleccion_pages_sin_capitulo_vacio() -> None:
    p5 = P("p5", page=5)
    p6 = P("p6", page=6)
    p7 = P("p7", page=7)
    p8 = P("p8", page=8)
    p9 = P("p9", page=9)
    blocks = [p5, p6, p7, p8, p9]
    outline = [(1, "A", 0), (1, "B", 5), (1, "C", 8)]

    chapters = build_chapters(blocks, outline)

    assert [c.title for c in chapters] == ["B", "C"]
    assert chapters[0].blocks == [p5, p6, p7]
    assert chapters[1].blocks == [p8, p9]


def test_build_chapters_modo_paginas() -> None:
    blocks = [P(f"p{i}", page=i) for i in range(45)]
    chapters = build_chapters(blocks, [])
    assert [c.title for c in chapters] == ["Páginas 1–20", "Páginas 21–40", "Páginas 41–45"]
    assert len(chapters[0].blocks) == 20
    assert len(chapters[1].blocks) == 20
    assert len(chapters[2].blocks) == 5


def test_build_chapters_vacio() -> None:
    assert build_chapters([], []) == []
    assert build_chapters([], [(1, "x", 0)]) == []


# --- assign_anchors ---------------------------------------------------------------------------


def test_assign_anchors() -> None:
    from pdf2epub.reflow.ir import Chapter

    p0 = P("intro", page=0)
    h_uno = H("Uno", level=1, page=1)
    p1 = P("a", page=1)
    h_dos = H("Dos", level=1, page=2)
    h_sub = H("Sub", level=2, page=2)
    p2 = P("b", page=2)

    chapters = [
        Chapter("Inicio", [p0], generated_heading=True),
        Chapter("Uno", [h_uno, p1], generated_heading=False),
        Chapter("Dos", [h_dos, h_sub, p2], generated_heading=True),
    ]

    assign_anchors(chapters)

    assert chapters[0].anchor == "h0001"
    assert h_uno.anchor == "h0002"
    assert chapters[1].anchor == "h0002"
    assert chapters[2].anchor == "h0003"
    assert h_dos.anchor == "h0004"
    assert h_sub.anchor == "h0005"

    anchors = [chapters[0].anchor, h_uno.anchor, chapters[2].anchor, h_dos.anchor, h_sub.anchor]
    assert len(anchors) == len(set(anchors))


# --- drop_decorative_figures (§6.12) ------------------------------------------------------------


def test_drop_decorative_figures_se_elimina(tmp_path: Path) -> None:
    (tmp_path / "deco.jpg").write_bytes(b"decorativo-xyz")
    blocks = [
        FIG(page=0, image="deco.jpg"),
        FIG(page=2, image="deco.jpg"),
        FIG(page=5, image="deco.jpg"),
        FIG(page=8, image="deco.jpg"),
    ]
    out = drop_decorative_figures(blocks, tmp_path, page_total=10)
    assert out == []


def test_drop_decorative_figures_repetida_se_conserva_y_unifica(tmp_path: Path) -> None:
    (tmp_path / "rep_a.jpg").write_bytes(b"misma-imagen")
    (tmp_path / "rep_b.jpg").write_bytes(b"misma-imagen")
    blocks = [FIG(page=1, image="rep_a.jpg"), FIG(page=3, image="rep_b.jpg")]
    out = drop_decorative_figures(blocks, tmp_path, page_total=10)
    assert len(out) == 2
    assert out[0].image == "rep_a.jpg"
    assert out[1].image == "rep_a.jpg"


def test_drop_decorative_figures_unicas_se_conservan(tmp_path: Path) -> None:
    (tmp_path / "u1.jpg").write_bytes(b"imagen-1")
    (tmp_path / "u2.jpg").write_bytes(b"imagen-2")
    blocks = [FIG(page=0, image="u1.jpg"), FIG(page=1, image="u2.jpg")]
    out = drop_decorative_figures(blocks, tmp_path, page_total=10)
    assert len(out) == 2
    assert {b.image for b in out} == {"u1.jpg", "u2.jpg"}
