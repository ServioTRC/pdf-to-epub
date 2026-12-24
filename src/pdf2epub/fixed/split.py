"""División de las páginas del modo fijo en partes que no superen un presupuesto en bytes."""

from __future__ import annotations

import math
from collections.abc import Sequence


def plan_parts(costs: Sequence[int], budget: int) -> list[tuple[int, int]]:
    """Reparte ``costs`` en rangos semiabiertos ``(inicio, fin)`` que no superen ``budget``.

    Los rangos son contiguos y cubren todas las posiciones de ``costs``, desde 0
    hasta ``len(costs)``. Lanza ``ValueError`` si ``budget`` no es positivo o si
    algún coste por sí solo ya supera el presupuesto.
    """
    if budget <= 0:
        raise ValueError("presupuesto no positivo")
    if any(c > budget for c in costs):
        raise ValueError("una página supera el tamaño máximo por parte")
    n = len(costs)
    total = sum(costs)
    if total <= budget:
        return [(0, n)]
    k = math.ceil(total / budget)
    target = total / k
    parts: list[tuple[int, int]] = []
    start, acc = 0, 0
    for i, c in enumerate(costs):
        if acc > 0 and (acc + c > budget or (acc >= target and len(parts) < k - 1)):
            parts.append((start, i))
            start, acc = i, 0
        acc += c
    parts.append((start, n))
    return parts
