"""Lo que comparten los comandos de la transcripción: ayuda y errores de uso en castellano, y salida UTF-8."""
import argparse
import re
import sys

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


def use_utf8_output():
    """En Windows, la salida por un pipe es cp1252 y un ✔ rompe el programa: se pasa a UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
