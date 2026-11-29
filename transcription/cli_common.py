"""Lo que comparten los comandos del repo (transcripción y corte): ayuda y errores de uso en castellano, salida UTF-8 y
cuándo se puede preguntar (nunca bajo un agente, en CI, sin terminal o con --no-input)."""
import argparse
import os
import re
import sys

FALSE_VALUES = ("", "0", "false")
TRUE_OVERRIDES = ("1", "true")
FALSE_OVERRIDES = ("0", "false")

ARGPARSE_TRANSLATIONS = (
    (re.compile(r"^the following arguments are required: (.+)$"), r"faltan: \1"),
    (re.compile(r"^unrecognized arguments: (.+)$"), r"no conozco: \1"),
    (re.compile(r"^argument (\S+): expected one argument$"), r"a \1 le falta el valor"),
    (re.compile(r"^argument (\S+): (.+)$"), r"\1: \2"),
)


class UsageError(Exception):
    """Uso incorrecto: el comando sale con 2 y dice qué falta o qué está mal."""


def translate_usage_message(message):
    for pattern, replacement in ARGPARSE_TRANSLATIONS:
        if pattern.match(message):
            return pattern.sub(replacement, message)
    return message


class SpanishParser(argparse.ArgumentParser):
    """argparse sin abreviaturas, con los títulos en castellano y los errores como UsageError (para el --json)."""

    def __init__(self, **options):
        super().__init__(formatter_class=SpanishHelpFormatter, allow_abbrev=False, add_help=False, **options)
        self._positionals.title = "argumentos"
        self._optionals.title = "opciones"

    def error(self, message):
        raise UsageError(translate_usage_message(message))


class SpanishHelpFormatter(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        return super().add_usage(usage, actions, groups, "uso: " if prefix is None else prefix)


def add_standard_options(parser, program, version):
    parser.add_argument("-h", "--help", action="help", help="muestra esta ayuda y termina")
    parser.add_argument("--version", action="version", version=f"{program} {version}", help="muestra la versión y termina")


def detect_agent(override_variable, signals, environment=None):
    """¿Lo corre un agente (Claude Code, Codex, Hermes)? override_variable=1 lo fuerza y =0 lo apaga; si no, se mira
    signals: pares (variable, valor esperado o None si alcanza con que exista)."""
    environment = os.environ if environment is None else environment
    override = environment.get(override_variable, "").strip().lower()
    if override in FALSE_OVERRIDES:
        return False
    if override in TRUE_OVERRIDES:
        return True
    for name, expected in signals:
        value = environment.get(name, "").strip().lower()
        if value and (expected is None or value == expected):
            return True
    return False


def prompting_allowed(no_input, agent, json_mode):
    """Se pregunta solo con una persona en la terminal: stdin y stderr son terminales, sin --no-input, sin --json,
    sin agente, fuera de CI y con una terminal que no sea «dumb»."""
    if no_input or agent or json_mode:
        return False
    if os.environ.get("CI", "").strip().lower() not in FALSE_VALUES or os.environ.get("TERM") == "dumb":
        return False
    return sys.stdin.isatty() and sys.stderr.isatty()


def use_utf8_output():
    """En Windows, la salida por un pipe es cp1252 y un ✔ rompe el programa: se pasa a UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
