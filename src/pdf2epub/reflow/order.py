"""Orden de lectura de las cajas de una página (§6.4 de design.md).

Las cajas anchas (al menos el 60 % del ancho del contenido de la página) actúan
como cortes horizontales que dividen la página en franjas. Dentro de cada
franja, las cajas restantes se agrupan en columnas por solapamiento
horizontal y se leen columna a columna, de arriba abajo.
"""

from __future__ import annotations

from collections.abc import Sequence

WIDE_FRACTION = 0.6
COLUMN_OVERLAP = 0.3

BBox = tuple[float, float, float, float]


def reading_order(boxes: Sequence[BBox]) -> list[int]:
    """Calcula el orden de lectura de `boxes` (bbox = x0, y0, x1, y1).

    Devuelve los índices de `boxes` en el orden en que deben leerse.
    """
    n = len(boxes)
    if n == 0:
        return []
    cx0 = min(b[0] for b in boxes)
    cx1 = max(b[2] for b in boxes)
    cw = cx1 - cx0
    if cw <= 0:
        return sorted(range(n), key=lambda i: (boxes[i][1], boxes[i][0]))
    wide = sorted(
        (i for i in range(n) if boxes[i][2] - boxes[i][0] >= WIDE_FRACTION * cw),
        key=lambda i: (boxes[i][1], boxes[i][0]),
    )
    wide_set = set(wide)
    slots: list[list[int]] = [[] for _ in range(len(wide) + 1)]
    for i in range(n):
        if i in wide_set:
            continue
        yc = (boxes[i][1] + boxes[i][3]) / 2
        k = sum(1 for w in wide if boxes[w][1] <= yc)
        slots[k].append(i)
    order: list[int] = []
    for k, slot in enumerate(slots):
        order.extend(_order_columns(slot, boxes))
        if k < len(wide):
            order.append(wide[k])
    return order


def _order_columns(idx: list[int], boxes: Sequence[BBox]) -> list[int]:
    """Agrupa `idx` en columnas por solapamiento horizontal y las ordena."""
    cols: list[dict] = []
    for i in sorted(idx, key=lambda i: (boxes[i][0], boxes[i][1])):
        x0, _, x1, _ = boxes[i]
        for c in cols:
            ov = min(x1, c["x1"]) - max(x0, c["x0"])
            if ov > 0 and ov >= COLUMN_OVERLAP * min(x1 - x0, c["x1"] - c["x0"]):
                c["items"].append(i)
                c["x0"], c["x1"] = min(c["x0"], x0), max(c["x1"], x1)
                break
        else:
            cols.append({"x0": x0, "x1": x1, "items": [i]})
    cols.sort(key=lambda c: c["x0"])
    out: list[int] = []
    for c in cols:
        out.extend(sorted(c["items"], key=lambda i: (boxes[i][1], boxes[i][0])))
    return out
