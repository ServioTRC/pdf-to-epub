"""Pruebas de pdf2epub.reflow.order (tarea 12, design.md §6.4)."""

from __future__ import annotations

import random

from pdf2epub.reflow.order import reading_order


def test_case_1_dos_columnas_con_titulos_a_media_columna() -> None:
    boxes = [
        (55, 58, 317, 230),  # 0 A
        (55, 238, 315, 470),  # 1 B
        (332, 58, 595, 290),  # 2 C
        (332, 297, 477, 309),  # 3 D
        (332, 313, 593, 485),  # 4 E
        (55, 477, 200, 489),  # 5 F
        (55, 493, 319, 725),  # 6 G
        (55, 734, 319, 830),  # 7 H
        (332, 494, 595, 638),  # 8 I
        (332, 644, 595, 830),  # 9 J
    ]
    assert reading_order(boxes) == [0, 1, 5, 6, 7, 2, 3, 4, 8, 9]


def test_case_2_imagenes_a_todo_el_ancho_y_ficha_tecnica_ancha() -> None:
    boxes = [
        (0, 56, 648, 262),  # 0 P
        (561, 265, 615, 272),  # 1 R
        (55, 282, 299, 296),  # 2 K
        (60, 299, 536, 340),  # 3 S
        (55, 343, 314, 450),  # 4 L
        (337, 344, 398, 354),  # 5 M
        (332, 357, 595, 450),  # 6 N
        (0, 462, 648, 650),  # 7 Q
        (569, 655, 615, 662),  # 8 T
        (55, 672, 279, 686),  # 9 U
        (60, 689, 313, 780),  # 10 V
        (332, 688, 595, 780),  # 11 X
    ]
    assert reading_order(boxes) == [0, 2, 1, 3, 4, 5, 6, 7, 9, 10, 8, 11]


def test_una_sola_columna_desordenada_se_ordena_por_y0() -> None:
    boxes = [
        (10, 300, 100, 320),
        (10, 100, 100, 120),
        (10, 200, 100, 220),
    ]
    assert reading_order(boxes) == [1, 2, 0]


def test_lista_vacia() -> None:
    assert reading_order([]) == []


def test_una_sola_caja() -> None:
    assert reading_order([(0, 0, 10, 10)]) == [0]


def test_cajas_de_ancho_0_no_lanzan_excepcion() -> None:
    boxes = [
        (50, 0, 50, 10),
        (50, 20, 50, 30),
    ]
    # No debe lanzar excepción; cw == 0, así que se ordena por (y0, x0).
    assert reading_order(boxes) == [0, 1]


def test_propiedad_resultado_es_permutacion() -> None:
    rnd = random.Random(3)
    for _ in range(30):
        n = rnd.randint(0, 15)
        boxes = []
        for _ in range(n):
            x0 = rnd.uniform(0, 500)
            y0 = rnd.uniform(0, 800)
            x1 = x0 + rnd.uniform(1, 300)
            y1 = y0 + rnd.uniform(1, 50)
            boxes.append((x0, y0, x1, y1))
        order = reading_order(boxes)
        assert sorted(order) == list(range(n))
