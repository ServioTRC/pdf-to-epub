"""Pruebas de pdf2epub.options."""

from __future__ import annotations

import pytest

from pdf2epub.errors import EmptyPdfError, EncryptedPdfError, InvalidPdfError, Pdf2EpubError
from pdf2epub.options import DEFAULT_JOBS, PROFILES, Options, parse_size, resolve_pages


class TestResolvePages:
    def test_none_devuelve_todas(self) -> None:
        assert resolve_pages(None, 5) == [0, 1, 2, 3, 4]

    def test_rango_simple(self) -> None:
        assert resolve_pages("1-3", 10) == [0, 1, 2]

    def test_lista_con_rango(self) -> None:
        assert resolve_pages("2, 4-5", 10) == [1, 3, 4]

    def test_rango_abierto_al_final(self) -> None:
        assert resolve_pages("8-", 10) == [7, 8, 9]

    def test_rango_abierto_al_principio(self) -> None:
        assert resolve_pages("-2", 10) == [0, 1]

    def test_duplicados_se_eliminan(self) -> None:
        assert resolve_pages("3,1-2,3", 10) == [0, 1, 2]

    def test_fin_se_recorta_al_total(self) -> None:
        assert resolve_pages("5-20", 10) == [4, 5, 6, 7, 8, 9]

    @pytest.mark.parametrize(
        "spec",
        ["0", "a", "3-1", "11", "1-2-3", ""],
    )
    def test_casos_invalidos(self, spec: str) -> None:
        with pytest.raises(ValueError):
            resolve_pages(spec, 10)


class TestParseSize:
    def test_formato_basico(self) -> None:
        assert parse_size("1264x1680") == (1264, 1680)

    def test_mayusculas_y_espacios(self) -> None:
        assert parse_size(" 800X600 ") == (800, 600)

    @pytest.mark.parametrize("text", ["100x100", "abc", "1264x", "7000x100"])
    def test_casos_invalidos(self, text: str) -> None:
        with pytest.raises(ValueError):
            parse_size(text)


class TestOptions:
    def test_valores_por_defecto(self) -> None:
        options = Options()
        assert options.box_width == 1264
        assert options.box_height == 1680
        assert options.max_part_bytes == 200_000_000
        assert options.reflow_image_max_side == 1264

    def test_perfiles(self) -> None:
        assert PROFILES["kindle-scribe"] == (1860, 2480)
        assert 1 <= DEFAULT_JOBS <= 6


class TestErrors:
    @pytest.mark.parametrize("error_cls", [InvalidPdfError, EncryptedPdfError, EmptyPdfError])
    def test_son_subclases_de_pdf2epuberror(self, error_cls: type[Exception]) -> None:
        assert issubclass(error_cls, Pdf2EpubError)
