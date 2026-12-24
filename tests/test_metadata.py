"""Pruebas de pdf2epub.metadata."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from pdf2epub.metadata import (
    build_meta,
    detect_language,
    is_junk_title,
    part_meta,
    title_from_filename,
)
from pdf2epub.options import Options

ES_PARAGRAPH = (
    "La conversión de documentos requiere reconstruir párrafos completos a partir de líneas "
    "sueltas, porque el texto que viene del PDF no es el mismo que el que se había escrito en "
    "el programa original. Cada línea termina donde la maquetación lo decidió, no donde "
    "termina la idea, y por eso hay que unir con cuidado lo que son frases y lo que son solo "
    "cortes de página entre las distintas secciones del libro cuando se procesa este archivo."
)

EN_PARAGRAPH = (
    "The conversion of documents requires that we rebuild complete paragraphs from the loose "
    "lines that were in the original file, because the text that comes from the PDF is not "
    "the same as what was written in the original program. Each line ends where the layout "
    "decided it would end, not where the idea itself ends, and that is why we have to be "
    "careful when we join what is a sentence and what is just a page break between sections."
)


class TestTitleFromFilename:
    def test_halo_escalation(self) -> None:
        assert title_from_filename("halo_escalationvolume1") == "Halo Escalationvolume1"

    def test_puntos_y_guiones(self) -> None:
        assert title_from_filename("mi-libro.de.prueba") == "Mi Libro De Prueba"

    def test_espacios_y_guiones_bajos_dobles(self) -> None:
        assert title_from_filename("  Libro   Raro__ ") == "Libro Raro"

    def test_solo_separadores(self) -> None:
        assert title_from_filename("___") == "Sin título"


class TestIsJunkTitle:
    @pytest.mark.parametrize(
        "title",
        ["Microsoft Word - libro.docx", "untitled", "x", "libro.indd"],
    )
    def test_titulos_basura(self, title: str) -> None:
        assert is_junk_title(title) is True

    def test_titulo_valido(self) -> None:
        assert is_junk_title("Halo: Escalation") is False


class TestDetectLanguage:
    def test_parrafo_espanol(self) -> None:
        assert detect_language(ES_PARAGRAPH) == "es"

    def test_parrafo_ingles(self) -> None:
        assert detect_language(EN_PARAGRAPH) == "en"

    def test_texto_vacio(self) -> None:
        assert detect_language("") is None

    def test_empate_devuelve_none(self) -> None:
        es = " ".join(["de"] * 10)
        en = " ".join(["the"] * 10)
        assert detect_language(f"{es} {en}") is None


class TestBuildMeta:
    def test_titulo_de_opciones(self, tmp_path: Path) -> None:
        pdf_path = tmp_path / "libro.pdf"
        pdf_path.write_bytes(b"%PDF-1.7\n")
        options = Options(title="Mi título")
        meta = build_meta(pdf_path, {}, options, "")
        assert meta.title == "Mi título"

    def test_titulo_y_autores_de_metadatos_del_pdf(self, tmp_path: Path) -> None:
        pdf_path = tmp_path / "libro.pdf"
        pdf_path.write_bytes(b"%PDF-1.7\n")
        options = Options()
        meta = build_meta(pdf_path, {"title": "Libro Bueno", "author": "Ana; Luis"}, options, "")
        assert meta.title == "Libro Bueno"
        assert meta.authors == ("Ana", "Luis")

    def test_titulo_basura_usa_nombre_de_archivo(self, tmp_path: Path) -> None:
        pdf_path = tmp_path / "mi_libro.pdf"
        pdf_path.write_bytes(b"%PDF-1.7\n")
        options = Options()
        meta = build_meta(pdf_path, {"title": "Microsoft Word - x.docx"}, options, "")
        assert meta.title == "Mi Libro"

    def test_idioma_de_opciones_tiene_prioridad(self, tmp_path: Path) -> None:
        pdf_path = tmp_path / "libro.pdf"
        pdf_path.write_bytes(b"%PDF-1.7\n")
        options = Options(language="es")
        meta = build_meta(pdf_path, {}, options, EN_PARAGRAPH)
        assert meta.language == "es"

    def test_sin_texto_ni_opcion_de_idioma(self, tmp_path: Path) -> None:
        pdf_path = tmp_path / "libro.pdf"
        pdf_path.write_bytes(b"%PDF-1.7\n")
        options = Options()
        meta = build_meta(pdf_path, {}, options, "")
        assert meta.language == "en"

    def test_identificador_estable(self, tmp_path: Path) -> None:
        pdf_path = tmp_path / "libro.pdf"
        pdf_path.write_bytes(b"%PDF-1.7\ncontenido de prueba\n")
        options = Options()
        meta1 = build_meta(pdf_path, {}, options, "")
        meta2 = build_meta(pdf_path, {}, options, "")
        assert meta1.identifier.startswith("urn:uuid:")
        assert meta1.identifier == meta2.identifier

    def test_modified_tiene_el_formato_correcto(self, tmp_path: Path) -> None:
        pdf_path = tmp_path / "libro.pdf"
        pdf_path.write_bytes(b"%PDF-1.7\n")
        options = Options()
        meta = build_meta(pdf_path, {}, options, "")
        assert re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", meta.modified)


class TestPartMeta:
    def test_titulo_y_identificador_de_parte(self, tmp_path: Path) -> None:
        pdf_path = tmp_path / "libro.pdf"
        pdf_path.write_bytes(b"%PDF-1.7\n")
        options = Options()
        meta = build_meta(pdf_path, {}, options, "")

        part2 = part_meta(meta, 2, 3)
        part1 = part_meta(meta, 1, 3)

        assert part2.title.endswith(" (parte 2 de 3)")
        assert part2.identifier != meta.identifier
        assert part2.identifier != part1.identifier
