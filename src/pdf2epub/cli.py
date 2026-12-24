"""CLI provisional de pdf2epub: solo entiende --version (la tarea 10 la reemplaza)."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from pdf2epub import __version__


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada provisional."""
    parser = argparse.ArgumentParser(prog="pdf2epub", description="Convierte PDFs a EPUB 3.")
    parser.add_argument(
        "--version",
        action="version",
        version=f"pdf2epub {__version__}",
        help='muestra "pdf2epub 0.1.0" y sale',
    )
    parser.parse_args(argv)
    return 0
