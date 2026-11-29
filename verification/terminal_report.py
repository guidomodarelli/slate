"""Salida del verificador en la terminal: pasos numerados, spinner y colores si la terminal los soporta; texto
plano (sin escapes ANSI ni animaciones) si hay NO_COLOR, si la salida está redirigida o si la terminal no puede."""
import os
import sys
import threading
import time

SYMBOLS = {"ok": "✔", "aviso": "⚠", "error": "✘", "info": "·"}
COLORS = {"ok": "\033[32m", "aviso": "\033[33m", "error": "\033[31m", "info": "\033[2m", "title": "\033[1;36m",
          "dim": "\033[2m", "bold": "\033[1m"}
RESET = "\033[0m"
HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"
CLEAR_LINE = "\r\033[K"
SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
SPINNER_INTERVAL_SECONDS = 0.08
WINDOWS_STD_OUTPUT_HANDLE = -11
WINDOWS_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
DETAIL_INDENT = "    "


def _enable_windows_ansi():
    try:
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.GetStdHandle(WINDOWS_STD_OUTPUT_HANDLE)
        mode = ctypes.c_uint32()
        if not kernel.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel.SetConsoleMode(handle, mode.value | WINDOWS_ENABLE_VIRTUAL_TERMINAL_PROCESSING))
    except (AttributeError, OSError):
        return False


def supports_color(stream):
    if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
        return False
    if not hasattr(stream, "isatty") or not stream.isatty():
        return False
    return _enable_windows_ansi() if os.name == "nt" else True


class Reporter:
    """Muestra el avance y el resultado de la verificación."""

    def __init__(self, stream=sys.stdout, total_steps=5, force_plain=False):
        """force_plain: texto plano aunque la terminal soporte color (por ejemplo, cuando lo corre un agente)."""
        self.stream = stream
        self.color = not force_plain and supports_color(stream)
        self.total_steps = total_steps
        self.step_number = 0
        self._spinner = None
        self._stop_spinner = threading.Event()

    def _paint(self, text, style):
        return f"{COLORS[style]}{text}{RESET}" if self.color else text

    def _write(self, text):
        self.stream.write(text)
        self.stream.flush()

    def banner(self, title):
        line = "─" * (len(title) + 4)
        self._write(self._paint(f"┌{line}┐\n│  {title}  │\n└{line}┘\n", "title"))

    def step(self, name):
        self.stop()
        self.step_number += 1
        label = f"[{self.step_number}/{self.total_steps}] {name}"
        if not self.color:
            self._write(f"{label}…\n")
            return
        self._stop_spinner.clear()
        self._spinner = threading.Thread(target=self._spin, args=(label,), daemon=True)
        self._write(HIDE_CURSOR)
        self._spinner.start()

    def _spin(self, label):
        started = time.monotonic()
        frame = 0
        while not self._stop_spinner.wait(SPINNER_INTERVAL_SECONDS):
            elapsed = time.monotonic() - started
            self._write(f"{CLEAR_LINE}{SPINNER_FRAMES[frame % len(SPINNER_FRAMES)]} {label} {self._paint(f'{elapsed:.0f}s', 'dim')}")
            frame += 1
        self._write(f"{CLEAR_LINE}{self._paint('•', 'dim')} {label}\n")

    def stop(self):
        """Frena el spinner y devuelve el cursor (también si algo falló)."""
        if self._spinner is not None:
            self._stop_spinner.set()
            self._spinner.join()
            self._spinner = None
            self._write(SHOW_CURSOR)

    def results(self, results, blank_line_before=True):
        if blank_line_before:
            self._write("\n")
        for result in results:
            lines = result.detail.split("\n")
            symbol = self._paint(SYMBOLS.get(result.status, "?"), result.status)
            self._write(f"{symbol} {self._paint(result.name, 'bold')}: {lines[0]}\n")
            for extra in lines[1:]:
                self._write(f"{DETAIL_INDENT}{extra}\n")

    def summary(self, results):
        errors = sum(result.status == "error" for result in results)
        warnings = sum(result.status == "aviso" for result in results)
        if errors:
            message, style = f"{errors} problema(s): no lo subas hasta corregirlos", "error"
        elif warnings:
            message, style = f"Sin errores, con {warnings} aviso(s): revisalos y mirá la hoja de cuadros", "aviso"
        else:
            message, style = "Todo bien: mirá la hoja de cuadros y ya se puede subir", "ok"
        self.box(message, style)

    def line(self, text, style=None):
        """Una línea suelta (con color solo si hay terminal que lo soporte)."""
        self.stop()
        self._write((self._paint(text, style) if style else text) + "\n")

    def box(self, message, style):
        """Resumen final en un recuadro doble, con el color del resultado (ok, aviso o error)."""
        self.stop()
        line = "═" * (len(message) + 4)
        self._write("\n" + self._paint(f"╔{line}╗\n║  {message}  ║\n╚{line}╝\n", style))

    def fatal(self, message):
        self.stop()
        self._write(self._paint(f"✘ No pude verificar: {message}\n", "error"))
