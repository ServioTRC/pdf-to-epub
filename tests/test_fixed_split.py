"""Pruebas de pdf2epub.fixed.split."""

from __future__ import annotations

import random

import pytest

from pdf2epub.fixed.split import plan_parts


@pytest.mark.parametrize(
    ("costs", "budget", "expected"),
    [
        ([10] * 10, 100, [(0, 10)]),
        ([10] * 10, 60, [(0, 5), (5, 10)]),
        ([10] * 10, 25, [(0, 2), (2, 4), (4, 6), (6, 8), (8, 10)]),
        ([], 10, [(0, 0)]),
    ],
)
def test_plan_parts_tabla(costs: list[int], budget: int, expected: list[tuple[int, int]]) -> None:
    assert plan_parts(costs, budget) == expected


def test_plan_parts_una_pagina_supera_el_presupuesto() -> None:
    with pytest.raises(ValueError):
        plan_parts([30, 30, 30], 20)


def test_plan_parts_mezcla_de_costes() -> None:
    costs = [5, 50, 5, 5, 50, 5]
    budget = 60
    parts = plan_parts(costs, budget)

    assert len(parts) <= 3
    assert parts[0][0] == 0
    assert parts[-1][1] == len(costs)
    for (_, e0), (s1, _) in zip(parts, parts[1:], strict=False):
        assert e0 == s1
    for start, end in parts:
        assert sum(costs[start:end]) <= budget


def test_plan_parts_presupuesto_no_positivo() -> None:
    with pytest.raises(ValueError):
        plan_parts([1, 2, 3], 0)


def test_plan_parts_propiedad_aleatoria() -> None:
    rnd = random.Random(1)
    for _ in range(50):
        length = rnd.randint(1, 40)
        costs = [rnd.randint(1, 20) for _ in range(length)]
        budget = rnd.randint(20, 100)
        # Nos aseguramos de que ningún coste por sí solo supere el presupuesto.
        costs = [min(c, budget) for c in costs]

        parts = plan_parts(costs, budget)

        assert parts[0][0] == 0
        assert parts[-1][1] == length
        for (_, e0), (s1, _) in zip(parts, parts[1:], strict=False):
            assert e0 == s1
        for start, end in parts:
            assert sum(costs[start:end]) <= budget
