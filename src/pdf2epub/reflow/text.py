"""Utilidades de texto del modo fluido: normalización, estilos y párrafos.

Reconstruye líneas y párrafos a partir de los spans que entrega PyMuPDF
Layout, corrigiendo los problemas descritos en el hallazgo 5 de §1 del
diseño (huecos entre spans, guiones de corte de línea, viñetas...).
"""

from __future__ import annotations

import statistics
import unicodedata
from collections.abc import Sequence

from pdf2epub.reflow.ir import Line, Run

TERMINAL_CHARS = frozenset(".!?…:;\"”»)]'’")
LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}
BULLETS = "•●▪◦‣∙·–—-*"


def round_half(x: float) -> float:
    """Redondea a la media unidad más cercana (0.5)."""
    return round(x * 2) / 2


def _collapse_whitespace(text: str) -> str:
    """Convierte cada secuencia de espacios en blanco (salvo U+00A0) en uno solo."""
    out: list[str] = []
    in_ws = False
    for ch in text:
        if ch != "\u00a0" and ch.isspace():
            if not in_ws:
                out.append(" ")
            in_ws = True
        else:
            out.append(ch)
            in_ws = False
    return "".join(out)


def normalize_text(s: str) -> str:
    """Normaliza el texto crudo de un span: NFC, ligaduras y caracteres de control.

    No elimina U+00AD (lo usa `join_lines`) ni junta espacios.
    """
    s = unicodedata.normalize("NFC", s)
    for ligature, replacement in LIGATURES.items():
        s = s.replace(ligature, replacement)
    out = []
    for ch in s:
        if unicodedata.category(ch) == "Cc":
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def span_is_bold(span: dict) -> bool:
    """Decide si un span de PyMuPDF está en negrita."""
    if span["flags"] & 16:
        return True
    font = span["font"].lower()
    return any(
        kw in font
        for kw in ("bold", "black", "heavy", "semibold", "demibold", "extrabold", "ultrabold")
    )


def span_is_italic(span: dict) -> bool:
    """Decide si un span de PyMuPDF está en cursiva."""
    if span["flags"] & 2:
        return True
    font = span["font"]
    lower = font.lower()
    if "italic" in lower or "oblique" in lower:
        return True
    tail = font.rsplit("-", 1)[-1]
    return tail.endswith("It")


def runs_text(runs: Sequence[Run]) -> str:
    """Concatena el texto de una secuencia de runs."""
    return "".join(r.text for r in runs)


def merge_runs(runs: Sequence[Run]) -> list[Run]:
    """Une los runs adyacentes con el mismo estilo y descarta los vacíos."""
    out: list[Run] = []
    for r in runs:
        if r.text == "":
            continue
        if out and out[-1].bold == r.bold and out[-1].italic == r.italic:
            out[-1] = Run(out[-1].text + r.text, out[-1].bold, out[-1].italic)
        else:
            out.append(Run(r.text, r.bold, r.italic))
    return out


def finalize_runs(runs: Sequence[Run]) -> list[Run]:
    """Limpia una lista de runs para dejarla lista para render (ver §5.16)."""
    working = [Run(r.text.replace("\u00ad", ""), r.bold, r.italic) for r in runs]
    working = [Run(_collapse_whitespace(r.text), r.bold, r.italic) for r in working]
    acc = ""
    for r in working:
        if r.text.startswith(" ") and acc.endswith(" "):
            r.text = r.text[1:]
        acc += r.text
    if working:
        working[0].text = working[0].text.lstrip(" ")
        working[-1].text = working[-1].text.rstrip(" ")
    return merge_runs(working)


def line_from_spans(spans: Sequence[dict]) -> Line | None:
    """Reconstruye una línea a partir de sus spans, insertando espacios donde falten (§6.5)."""
    runs: list[Run] = []
    kept: list[dict] = []
    prev_x1: float | None = None
    for s in sorted(spans, key=lambda sp: sp["bbox"][0]):
        t = normalize_text(s["text"])
        if t == "":
            continue
        if prev_x1 is not None:
            gap = s["bbox"][0] - prev_x1
            prev_ws = runs[-1].text[-1:].isspace()
            if gap > 0.15 * s["size"] and not prev_ws and not t[0].isspace():
                t = " " + t
        runs.append(Run(t, bold=span_is_bold(s), italic=span_is_italic(s)))
        kept.append(s)
        prev_x1 = s["bbox"][2]
    if not runs or runs_text(runs).strip() == "":
        return None
    bbox = (
        min(sp["bbox"][0] for sp in kept),
        min(sp["bbox"][1] for sp in kept),
        max(sp["bbox"][2] for sp in kept),
        max(sp["bbox"][3] for sp in kept),
    )
    big = max(kept, key=lambda sp: sp["size"])
    baseline = big["origin"][1] if "origin" in big else None
    return Line(
        bbox=bbox,
        runs=merge_runs(runs),
        size=max(sp["size"] for sp in kept),
        baseline=baseline,
    )


def _rstrip_runs(runs: list[Run]) -> None:
    """Quita los espacios finales del último run con texto no vacío y lo que viene detrás."""
    idx = None
    for i in range(len(runs) - 1, -1, -1):
        if runs[i].text.strip() != "":
            idx = i
            break
    if idx is None:
        runs.clear()
        return
    runs[idx] = Run(runs[idx].text.rstrip(), runs[idx].bold, runs[idx].italic)
    del runs[idx + 1 :]


def _lstrip_runs(runs: list[Run]) -> None:
    """Quita los espacios iniciales del primer run con texto no vacío y lo que viene antes."""
    idx = None
    for i, r in enumerate(runs):
        if r.text.strip() != "":
            idx = i
            break
    if idx is None:
        runs.clear()
        return
    runs[idx] = Run(runs[idx].text.lstrip(), runs[idx].bold, runs[idx].italic)
    del runs[:idx]


def _drop_last_char(runs: list[Run]) -> None:
    """Quita el último carácter del último run con texto no vacío."""
    for i in range(len(runs) - 1, -1, -1):
        if runs[i].text.strip() != "":
            runs[i] = Run(runs[i].text[:-1], runs[i].bold, runs[i].italic)
            return


def join_lines(lines: Sequence[Sequence[Run]]) -> list[Run]:
    """Une las líneas (listas de runs) de un párrafo en un solo texto (§6.6)."""
    out: list[Run] = []
    for line in lines:
        new = [Run(r.text, r.bold, r.italic) for r in line]
        nxt = runs_text(new).lstrip()
        if not nxt:
            continue
        if not out:
            out.extend(new)
            continue
        _rstrip_runs(out)
        _lstrip_runs(new)
        prev = runs_text(out)
        last, before = prev[-1:], prev[-2:-1]
        joins_without_space = last in ("-", "\u2010") and before.isalpha() and nxt[0].islower()
        if last == "\u00ad" or joins_without_space:
            _drop_last_char(out)
        elif last in ("-", "\u2010", "/", "—", "–"):
            pass
        else:
            out[-1] = Run(out[-1].text + " ", out[-1].bold, out[-1].italic)
        out.extend(new)
    return merge_runs(out)


def split_paragraphs(lines: Sequence[Line], box_x1: float) -> list[list[Line]]:
    """Divide las líneas de una caja de texto en párrafos (§6.6).

    Las cajas de línea de PyMuPDF Layout se ajustan a los glifos: una línea sin
    descendentes queda unos puntos más baja que las demás, así que el hueco entre
    cajas no es fiable para separar párrafos. Si todas las líneas traen `baseline`,
    se usa la distancia entre líneas base (que no depende de ascendentes ni
    descendentes); si no, se recurre a la regla antigua basada en el hueco entre
    cajas.
    """
    if len(lines) <= 1:
        return [list(lines)]
    if all(ln.baseline is not None for ln in lines):
        pitches = [
            cur.baseline - prev.baseline for prev, cur in zip(lines, lines[1:], strict=False)
        ]
        ref = min(statistics.median(pitches), 1.75 * max(ln.size for ln in lines))
        breaks = [p > 1.3 * ref for p in pitches]
    else:
        h = statistics.median(ln.bbox[3] - ln.bbox[1] for ln in lines)
        breaks = [
            cur.bbox[1] - prev.bbox[3] > 0.5 * h
            for prev, cur in zip(lines, lines[1:], strict=False)
        ]
    paras: list[list[Line]] = [[lines[0]]]
    for k, (prev, cur) in enumerate(zip(lines, lines[1:], strict=False)):
        prev_text = runs_text(prev.runs).rstrip()
        short = prev.bbox[2] < box_x1 - 3 * prev.size
        if breaks[k] or (short and prev_text[-1:] in TERMINAL_CHARS):
            paras.append([cur])
        else:
            paras[-1].append(cur)
    return paras


def _remove_prefix(runs: list[Run], n: int) -> list[Run]:
    """Quita los primeros `n` caracteres de una lista de runs, sin romper el estilo."""
    out: list[Run] = []
    remaining = n
    for r in runs:
        if remaining <= 0:
            out.append(Run(r.text, r.bold, r.italic))
            continue
        if len(r.text) <= remaining:
            remaining -= len(r.text)
            continue
        out.append(Run(r.text[remaining:], r.bold, r.italic))
        remaining = 0
    return out


def strip_bullet(runs: Sequence[Run]) -> list[Run]:
    """Quita la viñeta inicial (de `BULLETS`) de una lista de runs, si la hay."""
    text = runs_text(runs)
    stripped = text.lstrip(" ")
    lead_ws = len(text) - len(stripped)
    if stripped and stripped[0] in BULLETS and len(stripped) > 1 and stripped[1] == " ":
        return _remove_prefix(list(runs), lead_ws + 2)
    return list(runs)
