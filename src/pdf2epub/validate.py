"""Validación de EPUB con epubcheck.

Busca Java y el .jar de epubcheck, ejecuta epubcheck sobre un EPUB y
analiza su informe JSON.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path.home() / ".local" / "share" / "pdf2epub"


@dataclass(frozen=True)
class ValidationResult:
    """Resultado de ejecutar epubcheck sobre un EPUB."""

    fatals: int
    errors: int
    warnings: int
    messages: tuple[str, ...]  # como mucho 20, "ERROR(RSC-001) OEBPS/x.xhtml:12: texto"

    @property
    def ok(self) -> bool:
        """Verdadero si no hubo fatales ni errores."""
        return self.fatals == 0 and self.errors == 0


def find_java() -> str | None:
    """Busca un ejecutable de Java: variable de entorno, PATH o Java portátil."""
    env_java = os.environ.get("PDF2EPUB_JAVA")
    if env_java and Path(env_java).is_file():
        return env_java
    which_java = shutil.which("java")
    if which_java:
        return which_java
    portable = DATA_DIR / "jre" / "bin" / "java"
    if portable.is_file():
        return str(portable)
    return None


def find_epubcheck_jar() -> Path | None:
    """Busca el .jar de epubcheck: variable de entorno o la ubicación instalada."""
    env_jar = os.environ.get("PDF2EPUB_EPUBCHECK_JAR")
    if env_jar and Path(env_jar).is_file():
        return Path(env_jar)
    default_jar = DATA_DIR / "epubcheck" / "epubcheck.jar"
    if default_jar.is_file():
        return default_jar
    return None


def epubcheck_available() -> bool:
    """Verdadero si hay Java y el .jar de epubcheck disponibles."""
    return find_java() is not None and find_epubcheck_jar() is not None


def run_epubcheck(epub_path: Path, timeout: int = 900) -> ValidationResult | None:
    """Ejecuta epubcheck sobre `epub_path` y analiza su informe JSON.

    Devuelve `None` si falta Java o el .jar de epubcheck.
    """
    java = find_java()
    jar = find_epubcheck_jar()
    if java is None or jar is None:
        return None

    try:
        proc = subprocess.run(
            [java, "-jar", str(jar), str(epub_path), "-q", "--json", "-"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ValidationResult(1, 0, 0, ("epubcheck superó el tiempo límite",))

    try:
        report = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return ValidationResult(
            1,
            0,
            0,
            (
                f"epubcheck no devolvió un informe JSON (código {proc.returncode}): "
                f"{proc.stderr[:300]}",
            ),
        )

    checker = report.get("checker", {})
    fatals = checker.get("nFatal", 0)
    errors = checker.get("nError", 0)
    warnings = checker.get("nWarning", 0)

    messages: list[str] = []
    for msg in report.get("messages", []):
        severity = msg.get("severity")
        if severity not in ("FATAL", "ERROR", "WARNING"):
            continue
        locations = msg.get("locations") or [{}]
        location = locations[0]
        path = location.get("path", "")
        line = location.get("line", -1)
        suffix = f":{line}" if isinstance(line, int) and line > 0 else ""
        messages.append(f"{severity}({msg.get('ID')}) {path}{suffix}: {msg.get('message')}")
        if len(messages) == 20:
            break

    return ValidationResult(fatals, errors, warnings, tuple(messages))
