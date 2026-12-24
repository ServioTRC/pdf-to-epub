"""Interfaz de línea de órdenes de pdf2epub (§5.22 y §8 de design.md).

Analiza los argumentos, recorre los PDFs de entrada, elige el modo de cada
uno (fijo o fluido), llama al pipeline correspondiente y muestra el
progreso, el informe de ``--inspect`` y el resumen final.
"""

from __future__ import annotations

import argparse
import glob
import re
import sys
import time
import traceback
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from pdf2epub import __version__
from pdf2epub.errors import Pdf2EpubError
from pdf2epub.fixed.pipeline import convert_fixed
from pdf2epub.metadata import build_meta
from pdf2epub.options import (
    DEFAULT_JOBS,
    DEFAULT_MAX_PART_MB,
    DEFAULT_PROFILE,
    DEFAULT_QUALITY,
    PROFILES,
    Options,
    parse_size,
    resolve_pages,
)
from pdf2epub.pdfinfo import DocStats, analyze, decide_layout, open_pdf, sample_indices, sample_text
from pdf2epub.progress import Progress
from pdf2epub.reflow.pipeline import convert_reflow
from pdf2epub.validate import epubcheck_available, run_epubcheck

_LANGUAGE_RE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")


def _int_arg(text: str) -> int:
    """Convierte un argumento de línea de órdenes a entero (§8.1).

    Da un mensaje en español en lugar del que produce ``int`` directamente.
    """
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' no es un número entero") from None


@dataclass
class _Report:
    """Resultado de procesar una entrada (un PDF o una ruta problemática)."""

    name: str
    status: str  # "OK", "OMITIDO", "ERROR" o "ANALIZADO"
    layout: str | None = None
    n_files: int = 0
    size_mb: float = 0.0
    elapsed_s: float = 0.0
    detail: str = ""


def build_parser() -> argparse.ArgumentParser:
    """Construye el analizador de argumentos de la CLI (§8.1)."""
    parser = argparse.ArgumentParser(
        prog="pdf2epub",
        description=(
            "Convierte PDFs (cómics, libros de arte y libros de texto) a EPUB 3 "
            "para Calibre y Kindle."
        ),
    )
    parser.add_argument("inputs", metavar="ENTRADA", nargs="+", help="PDF o carpeta con PDFs")
    parser.add_argument(
        "-o",
        "--output-dir",
        metavar="DIR",
        default=None,
        help="carpeta de salida (por defecto, la del PDF)",
    )
    parser.add_argument(
        "--layout",
        choices=["auto", "fixed", "reflow"],
        default="auto",
        help="modo del EPUB (auto)",
    )
    parser.add_argument(
        "--profile",
        choices=list(PROFILES),
        default=DEFAULT_PROFILE,
        help="tamaño de página de destino (kindle-pw)",
    )
    parser.add_argument(
        "--size",
        metavar="ANCHOxALTO",
        default=None,
        help="tamaño máximo en píxeles; sustituye a --profile",
    )
    parser.add_argument(
        "--quality",
        metavar="N",
        type=_int_arg,
        default=DEFAULT_QUALITY,
        help="calidad JPEG, 40-95 (85)",
    )
    parser.add_argument(
        "--grayscale",
        action="store_true",
        help="imágenes en escala de grises",
    )
    parser.add_argument(
        "--max-part-mb",
        metavar="N",
        type=_int_arg,
        default=DEFAULT_MAX_PART_MB,
        help="tamaño máximo por EPUB fijo en MB; 0 = sin dividir (200)",
    )
    parser.add_argument(
        "--pages",
        metavar="RANGOS",
        default=None,
        help='páginas a convertir, p. ej. "1-10,15" (todas)',
    )
    parser.add_argument("--title", metavar="TEXTO", default=None, help="título del libro")
    parser.add_argument(
        "--author",
        metavar="TEXTO",
        action="append",
        default=None,
        help="autor (se puede repetir)",
    )
    parser.add_argument(
        "--language",
        metavar="CÓDIGO",
        default=None,
        help="idioma, p. ej. es o en (detectado)",
    )
    parser.add_argument(
        "--jobs",
        metavar="N",
        type=_int_arg,
        default=DEFAULT_JOBS,
        help=f"procesos en paralelo ({DEFAULT_JOBS})",
    )
    parser.add_argument(
        "--recursive", action="store_true", help="buscar PDFs también en subcarpetas"
    )
    parser.add_argument("--overwrite", action="store_true", help="sobrescribir EPUBs existentes")
    parser.add_argument("--no-validate", action="store_true", help="no ejecutar epubcheck")
    parser.add_argument(
        "--inspect", action="store_true", help="solo analizar y mostrar el modo elegido"
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="mostrar trazas de error")
    parser.add_argument(
        "--version",
        action="version",
        version=f"pdf2epub {__version__}",
        help='muestra "pdf2epub 0.1.0" y sale',
    )
    return parser


def options_from_args(args: argparse.Namespace) -> Options:
    """Construye ``Options`` a partir de los argumentos ya analizados (§8.1).

    Lanza ``ValueError`` (en español) si algún valor es inválido; ``main``
    convierte ese error en una salida con código 2.
    """
    if not (40 <= args.quality <= 95):
        raise ValueError("--quality debe estar entre 40 y 95.")
    if args.max_part_mb != 0 and not (10 <= args.max_part_mb <= 4000):
        raise ValueError("--max-part-mb debe ser 0 o estar entre 10 y 4000.")
    if not (1 <= args.jobs <= 32):
        raise ValueError("--jobs debe estar entre 1 y 32.")

    if args.size is not None:
        box_width, box_height = parse_size(args.size)
    else:
        box_width, box_height = PROFILES[args.profile]

    language: str | None = None
    if args.language is not None:
        if not _LANGUAGE_RE.match(args.language):
            raise ValueError(
                f"'{args.language}' no es un código de idioma válido (p. ej. es o en-US)."
            )
        primary, sep, rest = args.language.partition("-")
        language = primary.lower() + (sep + rest if sep else "")

    authors = tuple(a.strip() for a in (args.author or []) if a.strip())

    return Options(
        layout=args.layout,
        box_width=box_width,
        box_height=box_height,
        jpeg_quality=args.quality,
        grayscale=args.grayscale,
        max_part_bytes=args.max_part_mb * 1_000_000,
        pages_spec=args.pages,
        title=args.title,
        authors=authors,
        language=language,
        output_dir=Path(args.output_dir) if args.output_dir else None,
        overwrite=args.overwrite,
        recursive=args.recursive,
        jobs=args.jobs,
        validate=not args.no_validate,
        inspect=args.inspect,
        verbose=args.verbose,
    )


def collect_inputs(
    paths: Sequence[str], recursive: bool
) -> tuple[list[Path], list[tuple[str, str]]]:
    """Resuelve las rutas de entrada en una lista de PDFs y una de problemas (§8.2).

    Cada problema es ``(ruta_tal_como_se_escribió, mensaje)``. Los PDFs se
    deduplican por ruta resuelta, conservando el orden de aparición.
    """
    pdfs: list[Path] = []
    problems: list[tuple[str, str]] = []
    seen: set[Path] = set()

    def add(path: Path) -> None:
        resolved = path.resolve()
        if resolved in seen:
            return
        seen.add(resolved)
        pdfs.append(path)

    for raw in paths:
        p = Path(raw)
        if p.is_file():
            if p.suffix.lower() == ".pdf":
                add(p)
            else:
                problems.append((raw, "no es un PDF"))
        elif p.is_dir():
            iterator = p.rglob("*") if recursive else p.iterdir()
            found = sorted(
                (x for x in iterator if x.is_file() and x.suffix.lower() == ".pdf"),
                key=lambda x: str(x).lower(),
            )
            for f in found:
                add(f)
        elif p.exists():
            problems.append((raw, "no es un PDF"))
        else:
            problems.append((raw, "no existe"))

    return pdfs, problems


def existing_outputs(out_dir: Path, stem: str) -> list[Path]:
    """Devuelve los EPUB (completo y/o partes) que ya existen para ``stem`` (§8.3).

    El filtro por expresión regular evita atrapar libros como
    ``historia_partes_de_la_guerra.epub``, que el patrón de ``glob`` por sí
    solo confundiría con una parte de ``historia.epub``.
    """
    result: list[Path] = []
    single = out_dir / f"{stem}.epub"
    if single.exists():
        result.append(single)
    part_re = re.compile(re.escape(stem) + r"_parte\d+de\d+\.epub")
    parts = sorted(
        p for p in out_dir.glob(glob.escape(stem) + "_parte*de*.epub") if part_re.fullmatch(p.name)
    )
    result.extend(parts)
    return result


def _inspect_report(
    name: str,
    page_count: int,
    n_selected: int,
    n_sample: int,
    stats: DocStats,
    title: str,
    language: str,
    layout: str,
    forced_suffix: str,
) -> str:
    """Formatea el informe de ``--inspect`` de un PDF (§8.3, paso 6)."""
    mode_label = "fijo" if layout == "fixed" else "fluido"
    bookmarks = "sí" if stats.has_outline else "no"
    return (
        f"{name}\n"
        f"  páginas: {page_count} (seleccionadas: {n_selected}, muestra: {n_sample})\n"
        f"  imagen a página completa: {stats.full_image_ratio:.0%}\n"
        f"  imágenes grandes: {stats.image_heavy_ratio:.0%}\n"
        f"  densidad de texto (mediana): {stats.median_text_density:.1f} caracteres/pulgada²\n"
        f"  marcadores del PDF: {bookmarks}\n"
        f"  título: {title} | idioma: {language}\n"
        f"  modo: {mode_label}{forced_suffix}"
    )


def _run_epubcheck_on(written: Sequence[Path]) -> tuple[bool, list[str]]:
    """Valida los archivos de ``written`` con epubcheck y devuelve (ok, líneas)."""
    lines: list[str] = []
    all_ok = True
    for w in written:
        result = run_epubcheck(w)
        if result is None:
            continue
        if result.fatals == 0 and result.errors == 0 and result.warnings == 0:
            lines.append("  epubcheck: sin errores ni avisos")
        else:
            lines.append(
                f"  epubcheck: {result.fatals + result.errors} errores, {result.warnings} avisos"
            )
            lines.extend(f"    {msg}" for msg in result.messages[:10])
        if not result.ok:
            all_ok = False
    return all_ok, lines


def _process_pdf(
    pdf: Path, options: Options, do_validate: bool, used_out_paths: set[Path]
) -> _Report:
    """Procesa un solo PDF: lo analiza, lo convierte (o solo lo inspecciona) y valida (§8.3).

    Todo el procesamiento, incluidos los borrados, va dentro del mismo
    ``try``: un error de un PDF nunca detiene el lote. ``used_out_paths`` es
    el conjunto de rutas de salida ya usadas por otros PDFs de este mismo
    lote, para detectar colisiones.
    """
    name = pdf.name
    out_dir = options.output_dir or pdf.parent
    out_path = out_dir / f"{pdf.stem}.epub"
    start = time.monotonic()

    try:
        resolved_out = out_path.resolve()
        if not options.inspect:
            if resolved_out in used_out_paths:
                raise Pdf2EpubError(
                    f"otro PDF del lote produce el mismo EPUB ({out_path.name}); "
                    "usa -o con otra carpeta"
                )
            used_out_paths.add(resolved_out)

        stale: list[Path] = []
        if not options.inspect:
            existing = existing_outputs(out_dir, pdf.stem)
            if existing:
                if not options.overwrite:
                    return _Report(name=name, status="OMITIDO", detail="ya existe")
                stale = existing

        doc = open_pdf(pdf)
        try:
            page_count = doc.page_count
            try:
                indices = resolve_pages(options.pages_spec, page_count)
            except ValueError as exc:
                raise Pdf2EpubError(str(exc)) from exc
            sample_idx = [indices[i] for i in sample_indices(len(indices))]
            stats = analyze(doc, sample_idx)
            layout = options.layout if options.layout != "auto" else decide_layout(stats)
            meta = build_meta(pdf, doc.metadata or {}, options, sample_text(doc, sample_idx[:10]))
        finally:
            doc.close()

        if options.inspect:
            forced_suffix = " (forzado)" if options.layout != "auto" else ""
            print(
                _inspect_report(
                    name,
                    page_count,
                    len(indices),
                    len(sample_idx),
                    stats,
                    meta.title,
                    meta.language,
                    layout,
                    forced_suffix,
                )
            )
            return _Report(name=name, status="ANALIZADO", layout=layout)

        print(f"  modo: {'fijo' if layout == 'fixed' else 'fluido'}", file=sys.stderr)
        progress = Progress()
        if layout == "fixed":
            written = convert_fixed(pdf, out_path, options, meta, progress)
        else:
            written = convert_reflow(pdf, out_path, options, meta, progress)

        total_size = 0
        for w in written:
            size = w.stat().st_size
            total_size += size
            print(f"  → {w} ({size / 1_000_000:.1f} MB)", file=sys.stderr)

        written_resolved = {w.resolve() for w in written}
        for f in stale:
            if f.resolve() in written_resolved:
                continue
            try:
                f.unlink()
            except OSError as exc:
                print(f"  AVISO: no se pudo borrar {f}: {exc}", file=sys.stderr)

        status = "OK"
        detail = ""
        if do_validate:
            all_ok, lines = _run_epubcheck_on(written)
            for line in lines:
                print(line, file=sys.stderr)
            if not all_ok:
                status = "ERROR"
                detail = "epubcheck encontró errores"

        if layout == "reflow" and 0 < options.max_part_bytes < total_size:
            print(
                f"  AVISO: el EPUB pesa {total_size / 1_000_000:.0f} MB; Send to Kindle "
                f"admite hasta {options.max_part_bytes / 1_000_000:.0f} MB.",
                file=sys.stderr,
            )

        return _Report(
            name=name,
            status=status,
            layout=layout,
            n_files=len(written),
            size_mb=total_size / 1_000_000,
            elapsed_s=time.monotonic() - start,
            detail=detail,
        )
    except Pdf2EpubError as exc:
        print(f"  ERROR: {exc}", file=sys.stderr)
        return _Report(name=name, status="ERROR", detail=str(exc))
    except Exception as exc:  # noqa: BLE001 - se informa como error inesperado
        print(f"  ERROR inesperado: {type(exc).__name__}: {exc}", file=sys.stderr)
        if options.verbose:
            traceback.print_exc(file=sys.stderr)
        return _Report(name=name, status="ERROR", detail=f"{type(exc).__name__}: {exc}")


def _print_summary(reports: Sequence[_Report]) -> None:
    """Escribe el resumen final en stdout (§8.4)."""
    print("Resumen")
    width = max((len(r.name) for r in reports), default=0) + 2
    for r in reports:
        mode_label = "fijo" if r.layout == "fixed" else "fluido"
        if r.status == "OK":
            archivos = "archivo" if r.n_files == 1 else "archivos"
            files = f"{r.n_files} {archivos}"
            print(
                f"  {'OK':<11}{r.name:<{width}}{mode_label:<9}{files:<12}"
                f"{r.size_mb:>6.1f} MB {r.elapsed_s:>5.0f} s"
            )
        elif r.status == "ANALIZADO":
            print(f"  {'ANALIZADO':<11}{r.name:<{width}}{mode_label}")
        else:
            print(f"  {r.status:<11}{r.name:<{width}}{r.detail}")

    ok = sum(1 for r in reports if r.status == "OK")
    omitted = sum(1 for r in reports if r.status == "OMITIDO")
    errors = sum(1 for r in reports if r.status == "ERROR")
    analyzed = sum(1 for r in reports if r.status == "ANALIZADO")
    total_line = f"Total: {ok} convertidos, {omitted} omitidos, {errors} con error"
    if analyzed:
        total_line += f", {analyzed} analizados"
    print(total_line)


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada de la CLI (§8.2)."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        options = options_from_args(args)
    except ValueError as exc:
        parser.error(str(exc))
        return 2  # pragma: no cover - parser.error() ya sale con SystemExit(2)

    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)

    try:
        pdfs, problems = collect_inputs(args.inputs, options.recursive)

        if not pdfs and not problems:
            print("No se encontraron PDFs.")
            return 1

        do_validate = options.validate and not options.inspect
        if do_validate and not epubcheck_available():
            print(
                "AVISO: epubcheck no está disponible; ejecuta scripts/install_epubcheck.sh "
                "para validar los EPUB.",
                file=sys.stderr,
            )
            do_validate = False

        reports: list[_Report] = [
            _Report(name=raw, status="ERROR", detail=msg) for raw, msg in problems
        ]

        used_out_paths: set[Path] = set()
        total = len(pdfs)
        for k, pdf in enumerate(pdfs, start=1):
            print(f"[{k}/{total}] {pdf.name}", file=sys.stderr)
            reports.append(_process_pdf(pdf, options, do_validate, used_out_paths))

        _print_summary(reports)

        has_failures = any(r.status == "ERROR" for r in reports)
        return 1 if has_failures else 0
    except KeyboardInterrupt:
        print("Cancelado.", file=sys.stderr)
        return 130
