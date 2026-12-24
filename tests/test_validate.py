"""Pruebas de pdf2epub.validate."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from pdf2epub import validate

VALID_JSON = """\
{"checker": {"nFatal": 0, "nError": 1, "nWarning": 0},
 "messages": [{"ID": "RSC-001", "severity": "ERROR",
               "message": "File \\"OEBPS/images/i0001.jpg\\" could not be found.",
               "locations": [{"path": "OEBPS/images/i0001.jpg", "line": -1, "column": -1}]}]}
"""


class FakeCompletedProcess:
    """Simula el resultado de subprocess.run."""

    def __init__(self, stdout: str, stderr: str = "", returncode: int = 1) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def test_find_java_desde_variable_de_entorno(tmp_path: Path, monkeypatch) -> None:
    fake_java = tmp_path / "java"
    fake_java.write_text("")
    monkeypatch.setenv("PDF2EPUB_JAVA", str(fake_java))
    assert validate.find_java() == str(fake_java)


def test_find_epubcheck_jar_desde_variable_de_entorno(tmp_path: Path, monkeypatch) -> None:
    fake_jar = tmp_path / "epubcheck.jar"
    fake_jar.write_text("")
    monkeypatch.setenv("PDF2EPUB_EPUBCHECK_JAR", str(fake_jar))
    assert validate.find_epubcheck_jar() == fake_jar


def test_epubcheck_no_disponible_sin_java_ni_jar(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("PDF2EPUB_JAVA", raising=False)
    monkeypatch.delenv("PDF2EPUB_EPUBCHECK_JAR", raising=False)
    monkeypatch.setattr(validate, "DATA_DIR", tmp_path)
    monkeypatch.setattr(validate.shutil, "which", lambda name: None)
    assert validate.epubcheck_available() is False
    assert validate.run_epubcheck(tmp_path / "libro.epub") is None


def test_analiza_json_de_ejemplo(tmp_path: Path, monkeypatch) -> None:
    fake_java = tmp_path / "java"
    fake_java.write_text("")
    fake_jar = tmp_path / "epubcheck.jar"
    fake_jar.write_text("")
    monkeypatch.setenv("PDF2EPUB_JAVA", str(fake_java))
    monkeypatch.setenv("PDF2EPUB_EPUBCHECK_JAR", str(fake_jar))

    captured_cmd = {}

    def fake_run(cmd, **kwargs):
        captured_cmd["cmd"] = cmd
        return FakeCompletedProcess(VALID_JSON)

    monkeypatch.setattr(validate.subprocess, "run", fake_run)

    epub_path = tmp_path / "libro.epub"
    result = validate.run_epubcheck(epub_path)

    assert result is not None
    assert result.errors == 1
    assert result.fatals == 0
    assert result.warnings == 0
    assert result.ok is False
    assert result.messages[0].startswith("ERROR(RSC-001) OEBPS/images/i0001.jpg")
    assert captured_cmd["cmd"] == [
        str(fake_java),
        "-jar",
        str(fake_jar),
        str(epub_path),
        "-q",
        "--json",
        "-",
    ]


def test_stdout_no_json_da_un_fatal(tmp_path: Path, monkeypatch) -> None:
    fake_java = tmp_path / "java"
    fake_java.write_text("")
    fake_jar = tmp_path / "epubcheck.jar"
    fake_jar.write_text("")
    monkeypatch.setenv("PDF2EPUB_JAVA", str(fake_java))
    monkeypatch.setenv("PDF2EPUB_EPUBCHECK_JAR", str(fake_jar))
    monkeypatch.setattr(
        validate.subprocess,
        "run",
        lambda cmd, **kwargs: FakeCompletedProcess("no json", stderr="algo falló"),
    )

    result = validate.run_epubcheck(tmp_path / "libro.epub")
    assert result is not None
    assert result.fatals == 1
    assert result.errors == 0
    assert result.warnings == 0


def test_timeout_da_un_fatal(tmp_path: Path, monkeypatch) -> None:
    fake_java = tmp_path / "java"
    fake_java.write_text("")
    fake_jar = tmp_path / "epubcheck.jar"
    fake_jar.write_text("")
    monkeypatch.setenv("PDF2EPUB_JAVA", str(fake_java))
    monkeypatch.setenv("PDF2EPUB_EPUBCHECK_JAR", str(fake_jar))

    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=1)

    monkeypatch.setattr(validate.subprocess, "run", fake_run)

    result = validate.run_epubcheck(tmp_path / "libro.epub")
    assert result is not None
    assert result.fatals == 1
    assert result.messages == ("epubcheck superó el tiempo límite",)


@pytest.mark.epubcheck
def test_epubcheck_fixture_disponible(epubcheck) -> None:
    """La fixture `epubcheck` del conftest usa run_epubcheck de este módulo."""
    assert epubcheck is validate.run_epubcheck
