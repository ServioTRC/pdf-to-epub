"""Barra de progreso para la terminal y para archivos de registro (§5.4 de design.md)."""

from __future__ import annotations

import sys
import time
from typing import TextIO

_MIN_TTY_INTERVAL = 0.2


class Progress:
    """Informa del avance de una tarea larga en ``stream`` (por defecto ``sys.stderr``).

    Si ``stream`` es una terminal, reescribe una sola línea. Si no, escribe una
    línea nueva cada vez que se cruza una decena de porcentaje, sin repetir
    nunca el mismo porcentaje. Con ``enabled=False`` no escribe nada (se usa en
    las pruebas).
    """

    def __init__(self, stream: TextIO | None = None, enabled: bool = True) -> None:
        self._stream: TextIO = stream if stream is not None else sys.stderr
        self._enabled = enabled
        self._label = ""
        self._total = 0
        self._done = 0
        self._last_pct_written: int | None = None
        self._last_write_time = 0.0

    def start(self, label: str, total: int) -> None:
        """Inicia una nueva barra de progreso."""
        self._label = label
        self._total = total
        self._done = 0
        self._last_pct_written = None
        self._last_write_time = 0.0
        if not self._enabled:
            return
        if self._is_tty():
            self._write_tty()
        else:
            self._write_plain()

    def advance(self, n: int = 1) -> None:
        """Avanza ``n`` unidades (``done`` nunca supera ``total``)."""
        if not self._enabled:
            return
        self._done = min(self._total, self._done + n)
        if self._is_tty():
            now = time.monotonic()
            if self._done >= self._total or now - self._last_write_time >= _MIN_TTY_INTERVAL:
                self._write_tty()
        else:
            pct = self._pct()
            last = self._last_pct_written if self._last_pct_written is not None else -1
            if pct // 10 > last // 10:
                self._write_plain()

    def finish(self) -> None:
        """Termina la barra de progreso (asegura que se vea el 100 %)."""
        if not self._enabled:
            return
        if self._is_tty():
            self._write_tty()
            self._stream.write("\n")
            self._stream.flush()
        else:
            pct = self._pct()
            last = self._last_pct_written if self._last_pct_written is not None else -1
            if pct != last:
                self._write_plain()

    def _pct(self) -> int:
        if self._total == 0:
            return 100
        return self._done * 100 // self._total

    def _format(self) -> str:
        return f"  {self._label}: {self._done}/{self._total} ({self._pct()}%)"

    def _write_tty(self) -> None:
        self._stream.write("\r" + self._format())
        self._stream.flush()
        self._last_write_time = time.monotonic()

    def _write_plain(self) -> None:
        self._stream.write(self._format() + "\n")
        self._last_pct_written = self._pct()

    def _is_tty(self) -> bool:
        isatty = getattr(self._stream, "isatty", None)
        return bool(isatty and isatty())
