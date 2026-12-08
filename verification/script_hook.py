"""Hook de Claude Code (PreToolUse): antes de que «preproduction.py save <guion.json>» mande un guion a Reloop,
revisa que traiga su intención, su forma y su pedido (de la lista) y que el cierre cumpla el pedido
(closing_question.review_script): con «pregunta» una pregunta, con «comenta» la palabra clave, con «ninguno» nada.

Encuentra el guardado en el comando que Claude va a correr con Bash o PowerShell, siguiendo la carpeta y las
variables con el mismo lector de comandos que el hook de subidas (pre_upload_hook.scan_commands). Bloquea con el
código 2 si falta la intención, la forma o el pedido, si el cierre no cumple el pedido, y también si no encuentra o no puede leer el JSON (falla
cerrado). Los avisos (largo, pregunta de sí o no) no frenan: los dice preproduction.py al guardar. Los comandos que no
guardan un guion pasan enseguida.
"""
import argparse
import json
import os
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from closing_question import review_script  # noqa: E402
from pre_upload_hook import basename_of, expand_variables, scan_commands, to_native_path  # noqa: E402

SCRIPT_TOOL = "preproduction.py"
SCRIPT_MODULE = "preproduction"
SAVE_ACTION = "save"
SAVE_OPTIONS = ("--id",)
SAVE_FLAGS = ("--open",)
EXIT_ALLOW = 0
EXIT_BLOCK = 2
BLOCK_HEADER = "Guion sin guardar: lo frenó la revisión de su intención, su forma, su pedido y su cierre (verification/script_hook.py)."
FIX_ADVICE = ("Corregí el JSON del guion (campos «intencion», «forma» y «pedido», y un «cierre» que cumpla el pedido: "
              "skill-rules/preproduccion.md) y volvé a guardarlo.")
PATH_ADVICE = "Escribí la ruta del guion entera o relativa a la carpeta del comando (por ejemplo \".kit/guion.json\")."


@dataclass
class ScriptSave:
    """Un guardado de guion encontrado en el comando: el JSON ya resuelto, o el problema que impide revisarlo."""
    origin: str
    path: str = None
    problem: str = None


class _ArgumentError(Exception):
    """Los argumentos no siguen la gramática de «preproduction.py save»."""


class _SaveParser(argparse.ArgumentParser):
    def error(self, message):
        raise _ArgumentError(message)


def _save_parser():
    """La gramática de «preproduction.py save guion.json [--id <id>] [--open]»."""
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
    """Los guardados de guion de un comando simple (por ruta del script o con «-m preproduction»)."""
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
    """El motivo para frenar este guardado, o None si el guion trae su intención, su forma y su pedido y cierra como lo pide."""
    if save.problem:
        return f"«{save.origin}»: {save.problem}"
    try:
        with open(save.path, encoding="utf-8") as script_file:
            errors = review_script(json.load(script_file))
    except (OSError, ValueError) as error:   # json.JSONDecodeError es un ValueError
        return f"No pude leer el guion «{save.path}»: {type(error).__name__}: {error}"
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
