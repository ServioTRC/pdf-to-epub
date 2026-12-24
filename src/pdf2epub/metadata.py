"""Metadatos del libro: título, autores, idioma e identificador (§5.6 de design.md).

Este módulo decide los metadatos finales de un EPUB combinando lo que pidió
el usuario en las opciones, los metadatos que trae el propio PDF y, si hace
falta, lo que se puede deducir del nombre de archivo o del texto (idioma).
"""

from __future__ import annotations

import dataclasses
import hashlib
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

from pdf2epub.epub.model import BookMeta
from pdf2epub.options import Options

# Palabras funcionales frecuentes en español y en inglés, usadas por
# ``detect_language`` (§6.13 de design.md).
ES_WORDS = {
    "de",
    "la",
    "que",
    "el",
    "en",
    "y",
    "los",
    "del",
    "las",
    "un",
    "por",
    "con",
    "una",
    "para",
    "es",
    "al",
    "lo",
    "como",
    "más",
    "pero",
    "sus",
    "le",
    "ya",
    "este",
    "porque",
    "esta",
    "entre",
    "cuando",
    "muy",
    "sin",
    "sobre",
    "también",
    "fue",
    "había",
    "era",
    "son",
    "nos",
    "ni",
    "otro",
    "ese",
    "eso",
}
EN_WORDS = {
    "the",
    "of",
    "and",
    "to",
    "in",
    "is",
    "that",
    "it",
    "was",
    "for",
    "on",
    "are",
    "with",
    "as",
    "his",
    "they",
    "at",
    "be",
    "this",
    "from",
    "have",
    "or",
    "by",
    "one",
    "had",
    "not",
    "but",
    "what",
    "all",
    "were",
    "when",
    "we",
    "there",
    "been",
    "which",
    "their",
    "has",
    "would",
    "will",
    "who",
}

_WORD_RE = re.compile(r"[a-záéíóúüñ]+")
_LANGUAGE_MIN_MATCHES = 20
_LANGUAGE_RATIO = 1.5

_JUNK_TITLES = {"untitled", "sin título", "sin titulo", "document", "documento"}
_JUNK_SUFFIXES = (".pdf", ".doc", ".docx", ".indd", ".qxd", ".qxp", ".rtf", ".txt")
_JUNK_PREFIX = "microsoft word - "

_FILENAME_SEPARATORS_RE = re.compile(r"[_\-.]+")

_FINGERPRINT_CHUNK = 1024 * 1024


def now_utc_iso() -> str:
    """Devuelve la fecha y hora actuales en UTC, como "AAAA-MM-DDTHH:MM:SSZ"."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def title_from_filename(stem: str) -> str:
    """Obtiene un título legible a partir del nombre de archivo sin extensión (§6.14)."""
    text = _FILENAME_SEPARATORS_RE.sub(" ", stem)
    text = " ".join(text.split())
    if text and not any(c.isupper() for c in text):
        text = " ".join(w[:1].upper() + w[1:] for w in text.split())
    if not text:
        return "Sin título"
    return text


def is_junk_title(title: str) -> bool:
    """Indica si un título de metadatos del PDF no sirve y hay que ignorarlo (§6.14)."""
    t = title.strip().lower()
    if len(t) < 2:
        return True
    if t in _JUNK_TITLES:
        return True
    if t.startswith(_JUNK_PREFIX):
        return True
    return t.endswith(_JUNK_SUFFIXES)


def detect_language(text: str) -> str | None:
    """Detecta si un texto está en español o en inglés contando palabras frecuentes (§6.13)."""
    words = _WORD_RE.findall(text.lower())
    es_count = sum(1 for w in words if w in ES_WORDS)
    en_count = sum(1 for w in words if w in EN_WORDS)
    if es_count + en_count < _LANGUAGE_MIN_MATCHES:
        return None
    if es_count >= _LANGUAGE_RATIO * en_count:
        return "es"
    if en_count >= _LANGUAGE_RATIO * es_count:
        return "en"
    return None


def file_fingerprint(path: Path) -> str:
    """Calcula una huella del archivo: SHA-256 del primer MiB más su tamaño en bytes."""
    size = path.stat().st_size
    with path.open("rb") as f:
        chunk = f.read(_FINGERPRINT_CHUNK)
    digest = hashlib.sha256()
    digest.update(chunk)
    digest.update(str(size).encode())
    return digest.hexdigest()


def build_meta(
    pdf_path: Path, pdf_metadata: dict[str, str], options: Options, sample: str
) -> BookMeta:
    """Construye los metadatos del libro combinando opciones, PDF y texto de muestra."""
    title = (options.title or "").strip()
    if not title:
        pdf_title = " ".join((pdf_metadata.get("title") or "").split())
        if pdf_title and not is_junk_title(pdf_title):
            title = pdf_title
        else:
            title = title_from_filename(pdf_path.stem)

    authors = tuple(a for a in options.authors if a)
    if not authors:
        pdf_author = pdf_metadata.get("author") or ""
        authors = tuple(a.strip() for a in pdf_author.split(";") if a.strip())

    language = options.language or detect_language(sample) or "en"

    identifier = "urn:uuid:" + str(
        uuid.uuid5(uuid.NAMESPACE_URL, "pdf2epub:" + file_fingerprint(pdf_path))
    )

    return BookMeta(
        title=title,
        authors=authors,
        language=language,
        identifier=identifier,
        modified=now_utc_iso(),
    )


def part_meta(meta: BookMeta, part: int, total: int) -> BookMeta:
    """Ajusta los metadatos de una parte del libro (título e identificador distintos)."""
    identifier = "urn:uuid:" + str(
        uuid.uuid5(uuid.NAMESPACE_URL, f"{meta.identifier}#parte{part}de{total}")
    )
    return dataclasses.replace(
        meta,
        title=f"{meta.title} (parte {part} de {total})",
        identifier=identifier,
    )
