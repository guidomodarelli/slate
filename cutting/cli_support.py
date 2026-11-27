"""Lo que comparten los comandos de cutting/: modo agente, señales, números con coma y cómo terminar con un error
(en la terminal o en el JSON)."""
import io
import json
import os
import signal
import sys

import cutting_paths  # noqa: F401
from cli_common import detect_agent  # noqa: E402
from cut_settings import AGENT_OVERRIDE_VARIABLE, EXIT_TERMINATED  # noqa: E402
from settings import AGENT_ENVIRONMENT_SIGNALS  # noqa: E402
from terminal_report import Reporter  # noqa: E402


class Interrupted(Exception):
    """Cortado por el sistema (SIGTERM): se limpia igual que con Ctrl+C y sale con exit_code."""

    def __init__(self, exit_code):
        super().__init__(exit_code)
        self.exit_code = exit_code


def is_agent_session(environment=None):
    return detect_agent(AGENT_OVERRIDE_VARIABLE, AGENT_ENVIRONMENT_SIGNALS, environment)


def _cancel_on_break(signum, frame):
    raise KeyboardInterrupt


def _terminate(signum, frame):
    raise Interrupted(EXIT_TERMINATED)


def install_signal_handlers():
    signal.signal(signal.SIGTERM, _terminate)
    if hasattr(signal, "SIGBREAK"):   # Ctrl+Break en Windows: igual que Ctrl+C
        signal.signal(signal.SIGBREAK, _cancel_on_break)


def ignore_second_interrupt():
    """Un segundo Ctrl+C no corta el aviso de cancelado."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)


def decimal(value, decimals=2):
    """Número con coma decimal, como se lee en castellano."""
    return f"{value:.{decimals}f}".replace(".", ",")


def display_path(path):
    return os.path.normpath(path)


def make_reporter(arguments, total_steps=1):
    """(reporter, json_mode, agent): el progreso va a stderr; con --json, a ningún lado (stdout es el JSON)."""
    json_mode = "--json" in arguments
    agent = is_agent_session()
    reporter = Reporter(io.StringIO() if json_mode else sys.stderr, total_steps, force_plain=agent or json_mode)
    return reporter, json_mode, agent


def fail(reporter, json_mode, document, code, message, exit_code, program):
    """Termina con un error: una línea en la terminal o el JSON con «ok»: false y el código."""
    reporter.stop()
    if json_mode:
        document = dict(document, ok=False, error={"code": code, "message": message,
                                                     "ayuda": f"python cutting/{program} --help"})
        print(json.dumps(document, ensure_ascii=False))
    else:
        reporter.line(f"✘ {message}", "error")
    return exit_code
