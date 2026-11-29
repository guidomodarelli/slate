"""Hook de Claude Code (PreToolUse): antes de que «preproduccion.py guardar <guion.json>» mande un guion a Felia,
revisa que cierre con la pregunta final (closing_question.py).

Encuentra el guardado en el comando que Claude va a correr con Bash o PowerShell, siguiendo la carpeta y las
variables con el mismo lector de comandos que el hook de subidas (pre_upload_hook.scan_commands). Bloquea con el
código 2 si falta la pregunta final o no es una pregunta, y también si no encuentra o no puede leer el JSON (falla
cerrado). Los avisos (largo, pregunta de sí o no) no frenan: los dice preproduccion.py al guardar. Los comandos que no
guardan un guion pasan enseguida.
"""
import argparse
import json
import os
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from closing_question import closing_of_script, review_closing  # noqa: E402
from pre_upload_hook import basename_of, expand_variables, scan_commands, to_native_path  # noqa: E402
from results import ERROR  # noqa: E402

SCRIPT_TOOL = "preproduccion.py"
SCRIPT_MODULE = "preproduccion"
SAVE_ACTION = "guardar"
SAVE_OPTIONS = ("--id",)
SAVE_FLAGS = ("--abrir",)
EXIT_ALLOW = 0
EXIT_BLOCK = 2
BLOCK_HEADER = "Guion sin guardar: lo frenó la revisión de la pregunta final (verification/script_hook.py)."
FIX_ADVICE = ("Sumale al JSON del guion el campo «cierre» con la pregunta final (skill-rules/preproduccion.md) y volvé a "
              "guardarlo.")
PATH_ADVICE = "Escribí la ruta del guion entera o relativa a la carpeta del comando (por ejemplo \".kit/guion.json\")."


@dataclass
class ScriptSave:
    """Un guardado de guion encontrado en el comando: el JSON ya resuelto, o el problema que impide revisarlo."""
    origin: str
    path: str = None
    problem: str = None


class _ArgumentError(Exception):
    """Los argumentos no siguen la gramática de «preproduccion.py guardar»."""


class _SaveParser(argparse.ArgumentParser):
    def error(self, message):
        raise _ArgumentError(message)


def _save_parser():
    """La gramática de «preproduccion.py guardar guion.json [--id <id>] [--abrir]»."""
    parser = _SaveParser(prog=f"{SCRIPT_TOOL} {SAVE_ACTION}", add_help=False)
    parser.add_argument("ruta")
    for option in SAVE_OPTIONS:
        parser.add_argument(option)
    for flag in SAVE_FLAGS:
        parser.add_argument(flag, action="store_true")
    return parser


def _save_from_arguments(arguments, folder, variables):
    origin = f"{SCRIPT_TOOL} {SAVE_ACTION}"
    try:
        options = _save_parser().parse_known_args(arguments)[0]
    except _ArgumentError as error:
        return ScriptSave(origin, problem=f"no encontré el guion en los argumentos ({error}). {PATH_ADVICE}")
    expanded, unresolved = expand_variables(options.ruta, variables)
    if unresolved:
        return ScriptSave(origin, problem=f"el guion sale de una variable que no puedo leer "
                                          f"({', '.join('$' + name for name in unresolved)}). {PATH_ADVICE}")
    path = to_native_path(expanded, folder)
    if path is None:
        return ScriptSave(origin, problem=f"no sé desde qué carpeta se resuelve «{options.ruta}». {PATH_ADVICE}")
    if not os.path.isfile(path):
        return ScriptSave(origin, problem=f"no encontré el guion «{path}». {PATH_ADVICE}")
    return ScriptSave(origin, path=path)


def _saves_in(words, folder, variables):
    """Los guardados de guion de un comando simple (por ruta del script o con «-m preproduccion»)."""
    saves = []
    for index, word in enumerate(words):
        following = words[index + 1] if index + 1 < len(words) else None
        if following != SAVE_ACTION:
            continue
        name = basename_of(expand_variables(word, variables)[0]).lower()
        previous = words[index - 1] if index else ""
        if name == SCRIPT_TOOL or (previous == "-m" and word.lower() == SCRIPT_MODULE):
            saves.append(_save_from_arguments(words[index + 2:], folder, variables))
    return saves


def find_saves(command, working_folder, powershell=False):
    """Los guardados de guion del comando, cada uno con su JSON resuelto o el problema que impide revisarlo."""
    try:
        return scan_commands(command, working_folder, powershell, _saves_in)
    except ValueError as error:
        return [ScriptSave("comando", problem=f"no pude leer el comando ({error}): revisá las comillas")]


def mentions_save(text):
    """¿El texto nombra un guardado de guion? Es el filtro rápido: lo demás pasa sin analizar."""
    lowered = text.lower()
    return SCRIPT_MODULE in lowered and SAVE_ACTION in lowered


def _report(save):
    """El motivo para frenar este guardado, o None si el guion cierra con su pregunta final."""
    if save.problem:
        return f"«{save.origin}»: {save.problem}"
    try:
        with open(save.path, encoding="utf-8") as script_file:
            closing = closing_of_script(json.load(script_file))
    except (OSError, ValueError) as error:   # json.JSONDecodeError es un ValueError
        return f"No pude leer el guion «{save.path}»: {type(error).__name__}: {error}"
    errors = [reason for status, reason in review_closing(closing) if status == ERROR]
    if not errors:
        return None
    return f"«{save.path}»: " + "; ".join(errors)


def _command_of(payload):
    tool_input = payload.get("tool_input")
    if tool_input is None:
        return ""
    if not isinstance(tool_input, dict) or not isinstance(tool_input.get("command", ""), str):
        raise ValueError(f"script_hook: «tool_input» no trae el comando como texto ({str(tool_input)[:80]})")
    return tool_input.get("command", "")


def run(payload):
    """Devuelve (código de salida, mensaje para Claude)."""
    command = _command_of(payload)
    if not mentions_save(command):
        return EXIT_ALLOW, ""
    powershell = payload.get("tool_name") == "PowerShell"
    reports = [report for report in map(_report, find_saves(command, payload.get("cwd") or os.getcwd(), powershell))
               if report]
    if not reports:
        return EXIT_ALLOW, ""
    return EXIT_BLOCK, f"{BLOCK_HEADER}\n\n" + "\n".join(reports) + f"\n{FIX_ADVICE}\n"


def main():
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    try:
        exit_code, message = run(json.loads(raw) if raw.strip() else {})
    except Exception as error:   # un error del hook no deja pasar un guardado sin revisar (y no traba lo demás)
        if not mentions_save(raw):
            return EXIT_ALLOW
        exit_code = EXIT_BLOCK
        message = f"{BLOCK_HEADER}\n\nEl hook no pudo revisar el comando ({type(error).__name__}: {error}).\n{FIX_ADVICE}\n"
    if message:
        sys.stderr.buffer.write(message.encode("utf-8", errors="replace"))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
