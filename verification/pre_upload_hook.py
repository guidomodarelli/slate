"""Hook de Claude Code (PreToolUse): antes de cada subida a Reloop verifica el video con el verificador de reels.

Encuentra las subidas en el comando que Claude va a correr con Bash o PowerShell:
  · «reloop.py upload <video> …», con el script por ruta, en una variable del mismo comando o con «python -m reloop»;
  · «scale.py make <tablero> <pedido> --video <video>» (scale.py sube ese video por dentro).
Lee los argumentos con la misma gramática que reloop.py (opciones en cualquier orden y «--opcion=valor»)
y resuelve la ruta como la shell: cd, pushd, Set-Location, Push-Location, subshells, ~, $HOME, ${HOME},
$env:NOMBRE y las variables asignadas en el mismo comando.

Verifica los reels (--skill reel, o videos 1080×1920 con audio) y los informes editoriales de EKIA, incluso
al unir piezas o subir videos horizontales. Falla cerrado: si el comando sube algo y el hook no encuentra el video, no entiende el
comando o no puede verificarlo, bloquea con el código 2 (el único que bloquea en Claude Code) y le explica a Claude qué
hacer. Los comandos que no suben nada pasan enseguida: numpy y el verificador se cargan solo si hay una subida.
"""
import argparse
import io
import json
import os
import re
import shlex
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

UPLOAD_SCRIPT = "reloop.py"
UPLOAD_MODULE = "reloop"
UPLOAD_ACTION = "upload"
SCALE_SCRIPT = "scale.py"
SCALE_UPLOAD_ACTION = "make"
REEL_SKILL = "reel"
MODULE_FLAG = "-m"
UPLOAD_OPTIONS = ("--title", "--folder", "--status", "--fps", "--skill", "--transcript", "--script-id", "--code")
SCALE_POSITIONALS = ("board", "job")
SCALE_OPTIONS = ("--video", "--chat", "--name")
SCALE_REPEATED_OPTIONS = ("--piece",)
CHANGE_DIRECTORY_COMMANDS = {"cd", "chdir", "pushd", "set-location", "sl", "push-location"}
PUSH_DIRECTORY_COMMANDS = {"pushd", "push-location"}
POP_DIRECTORY_COMMANDS = {"popd", "pop-location"}
PATH_PARAMETERS = {"-path", "-literalpath"}
EXPORT_KEYWORD = "export"
# Comandos que solo muestran o buscan texto: si nombran la subida, no suben nada.
NON_EXECUTING_COMMANDS = {"echo", "printf", "grep", "egrep", "rg", "cat", "head", "tail", "less", "more", "git", "type",
                          "write-output", "write-host", "select-string", "get-content"}
SEPARATOR_CHARACTERS = set(";&|\n")
SUBSHELL_OPEN = "("
SUBSHELL_CLOSE = ")"
BASH_PUNCTUATION = ";&|()\n"
POWERSHELL_PUNCTUATION = ";&|\n"
LEXER_WHITESPACE = " \t\r"
BASH_LINE_CONTINUATION = "\\\n"
POWERSHELL_LINE_CONTINUATION = "`\n"
QUOTES = "\"'"
ASSIGNMENT = re.compile(r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*)=(?P<value>.*)$", re.DOTALL)
POWERSHELL_ASSIGNMENT = re.compile(r"^\$(?P<name>[A-Za-z_][A-Za-z0-9_]*)=(?P<value>.*)$", re.DOTALL)
POWERSHELL_VARIABLE = re.compile(r"^\$(?P<name>[A-Za-z_][A-Za-z0-9_]*)$")
PLAIN_VARIABLE = re.compile(r"^\$\{?[A-Za-z_][A-Za-z0-9_]*\}?$")
VARIABLE_REFERENCE = re.compile(r"\$\{(?P<braced>[A-Za-z_][A-Za-z0-9_]*)\}|\$env:(?P<environment>[A-Za-z_][A-Za-z0-9_]*)"
                                r"|\$(?P<plain>[A-Za-z_][A-Za-z0-9_]*)")
REDIRECTION_OPERATOR = re.compile(r"^\d*(>>?|<)$")
REDIRECTION_PREFIX = re.compile(r"^\d*[<>]")
GIT_BASH_DRIVE_PATH = re.compile(r"^/([a-zA-Z])(/.*)?$")
PATH_SEPARATORS = re.compile(r"[\\/]")
HOME_VARIABLE = "home"
EXIT_ALLOW = 0
EXIT_BLOCK = 2
BLOCK_HEADER = "Subida a Reloop bloqueada por la verificación automática (verification/pre_upload_hook.py)."
FIX_ADVICE = (
    "Si solo falta la revisión, completala sobre el mismo MP4. Si cambia el video, guardá una versión nueva. "
    "Verificá la entrega con verification/verify_reel.py (incluye verification/lint_reel.py) y volvé a subirla.")
PATH_ADVICE = "Escribí la ruta del video entera y entre comillas (por ejemplo \"$HOME/Documents/…/reel_v2.mp4\")."
SCALE_WITHOUT_VIDEO_ADVICE = (
    "«scale.py make» sin --video arma el video y lo sube sin que nadie lo verifique. Armalo primero con "
    "«scale.py join <tablero> <pedido> --output <video>», verificalo con verification/verify_reel.py y subilo con "
    "«scale.py make <tablero> <pedido> --video <video>».")


@dataclass
class Upload:
    """Una subida encontrada en el comando: el video ya resuelto, o el problema que impide verificarlo."""
    origin: str
    video: str = None
    transcription: str = None
    skill: str = None
    problem: str = None


class CommandArgumentError(Exception):
    """Los argumentos de la subida no siguen la gramática de reloop.py (o de scale.py)."""


class _CommandParser(argparse.ArgumentParser):
    """argparse que avisa con una excepción en vez de imprimir el uso y terminar el proceso."""

    def error(self, message):
        raise CommandArgumentError(message)


def _upload_parser():
    """La misma gramática que «reloop.py upload» (reloop.py, build_parser)."""
    parser = _CommandParser(prog=f"{UPLOAD_SCRIPT} {UPLOAD_ACTION}", add_help=False, allow_abbrev=False)
    parser.add_argument("video")
    parser.add_argument("--pauses", nargs="+")
    for option in UPLOAD_OPTIONS:
        parser.add_argument(option)
    return parser


def _scale_parser():
    """La gramática de «scale.py make <tablero> <pedido> [--video …] [--piece …]»."""
    parser = _CommandParser(prog=f"{SCALE_SCRIPT} {SCALE_UPLOAD_ACTION}", add_help=False)
    for positional in SCALE_POSITIONALS:
        parser.add_argument(positional)
    for option in SCALE_OPTIONS:
        parser.add_argument(option)
    for option in SCALE_REPEATED_OPTIONS:
        parser.add_argument(option, action="append")
    return parser


def to_native_path(path, base_folder, *, powershell=False):
    """Resolve native, Git Bash and home paths. Pass powershell only for paths handled by its filesystem provider."""
    path = path.strip()
    if powershell and os.name == "posix":
        # Only provider paths use both separators. Normalize before expanding ~ or resolving .. components.
        path = PATH_SEPARATORS.sub("/", path)
    if path.startswith("~"):
        path = os.path.expanduser(path)
    drive_match = GIT_BASH_DRIVE_PATH.match(path)
    if drive_match and os.name == "nt":
        path = f"{drive_match.group(1).upper()}:{drive_match.group(2) or '/'}"
    if not os.path.isabs(path):
        if base_folder is None:
            return None
        path = os.path.join(base_folder, path)
    return os.path.normpath(path)


def _expand(text, variables):
    """Reemplaza $X, ${X} y $env:X con las variables del comando o del entorno. Devuelve (texto, nombres sin resolver)."""
    unresolved = []

    def replace(match):
        name = match.group("braced") or match.group("environment") or match.group("plain")
        value = variables.get(name.lower())
        if value is None and name.lower() == HOME_VARIABLE:
            value = os.path.expanduser("~")
        if value is None:
            value = os.environ.get(name)
        if value is None:
            unresolved.append(name)
            return match.group(0)
        return value

    return VARIABLE_REFERENCE.sub(replace, text), unresolved


def _basename(token):
    return PATH_SEPARATORS.split(token.rstrip("\\/"))[-1]


def _unquote(token):
    if len(token) >= 2 and token[0] in QUOTES and token[-1] == token[0]:
        return token[1:-1]
    return token


def _tokens(command, powershell):
    """Palabras y separadores del comando, sin comillas. Los saltos de línea separan comandos, como en la shell."""
    if powershell:
        lexer = shlex.shlex(command.replace(POWERSHELL_LINE_CONTINUATION, " "), posix=False, punctuation_chars=POWERSHELL_PUNCTUATION)
    else:
        lexer = shlex.shlex(command.replace(BASH_LINE_CONTINUATION, " "), posix=True, punctuation_chars=BASH_PUNCTUATION)
    lexer.whitespace = LEXER_WHITESPACE
    lexer.whitespace_split = True
    tokens = list(lexer)
    return [_unquote(token) for token in tokens] if powershell else tokens


def _is_separator(token):
    return bool(token) and set(token) <= SEPARATOR_CHARACTERS


def _without_redirections(arguments):
    """Saca «2>&1», «> salida.txt» y parecidos: no son argumentos de la subida."""
    kept, skip_target = [], False
    for argument in arguments:
        if skip_target:
            skip_target = False
            continue
        if REDIRECTION_PREFIX.match(argument):
            skip_target = bool(REDIRECTION_OPERATOR.match(argument))
            continue
        kept.append(argument)
    return kept


def _resolve(text, folder, variables):
    """(ruta del archivo, problema): el problema dice por qué no se puede verificar esa ruta."""
    expanded, unresolved = _expand(text, variables)
    if unresolved:
        names = ", ".join(f"${name}" for name in unresolved)
        return None, f"el video sale de una variable que no puedo leer ({names}). {PATH_ADVICE}"
    path = to_native_path(expanded, folder)
    if path is None:
        return None, f"no sé desde qué carpeta se resuelve «{text}». {PATH_ADVICE}"
    if not os.path.isfile(path):
        return None, f"no encontré el video «{path}». {PATH_ADVICE}"
    return path, None


def _upload_from_arguments(arguments, folder, variables, origin):
    try:
        options = _upload_parser().parse_known_args(_without_redirections(arguments))[0]
    except CommandArgumentError as error:
        return Upload(origin, problem=f"no encontré el video en los argumentos ({error}). {PATH_ADVICE}")
    upload = Upload(origin, skill=options.skill)
    upload.video, upload.problem = _resolve(options.video, folder, variables)
    if options.transcript:
        upload.transcription, _ = _resolve(options.transcript, folder, variables)
    return upload


def _scale_upload_from_arguments(arguments, folder, variables, origin):
    try:
        options = _scale_parser().parse_known_args(_without_redirections(arguments))[0]
    except CommandArgumentError as error:
        return Upload(origin, problem=f"no entendí los argumentos ({error}). {SCALE_WITHOUT_VIDEO_ADVICE}")
    if not options.video:
        return Upload(origin, problem=SCALE_WITHOUT_VIDEO_ADVICE)
    upload = Upload(origin)
    upload.video, upload.problem = _resolve(options.video, folder, variables)
    return upload


def _uploads_in(words, folder, variables):
    """Las subidas de un comando simple (sin separadores)."""
    uploads = []
    for index, word in enumerate(words):
        following = words[index + 1] if index + 1 < len(words) else None
        expanded, unresolved = _expand(word, variables)
        name = _basename(expanded).lower()
        if following == UPLOAD_ACTION and UPLOAD_SCRIPT in (name, _basename(word).lower()):
            uploads.append(_upload_from_arguments(words[index + 2:], folder, variables, f"{UPLOAD_SCRIPT} {UPLOAD_ACTION}"))
        elif following == UPLOAD_ACTION and unresolved and PLAIN_VARIABLE.match(word):
            uploads.append(Upload(f"{word} {UPLOAD_ACTION}", problem=f"no sé qué script corre «{word} {UPLOAD_ACTION}»: escribí "
                                                                     f"la ruta de {UPLOAD_SCRIPT} en el mismo comando"))
        elif (word == MODULE_FLAG and following is not None and following.lower() == UPLOAD_MODULE
              and index + 2 < len(words) and words[index + 2] == UPLOAD_ACTION):
            uploads.append(_upload_from_arguments(words[index + 3:], folder, variables, f"-m {UPLOAD_MODULE} {UPLOAD_ACTION}"))
        elif following == SCALE_UPLOAD_ACTION and name == SCALE_SCRIPT:
            uploads.append(_scale_upload_from_arguments(words[index + 2:], folder, variables, f"{SCALE_SCRIPT} {SCALE_UPLOAD_ACTION}"))
    return uploads


def _take_assignments(words, variables, powershell):
    """Guarda las asignaciones del principio del comando (NOMBRE=valor, export NOMBRE=valor, $nombre = valor) y
    devuelve el resto de las palabras."""
    position = 0
    while position < len(words):
        word = words[position]
        if not powershell and word == EXPORT_KEYWORD and position + 1 < len(words):
            position += 1
            continue
        if powershell and POWERSHELL_VARIABLE.match(word) and position + 2 < len(words) and words[position + 1] == "=":
            variables[POWERSHELL_VARIABLE.match(word)["name"].lower()] = _expand(words[position + 2], variables)[0]
            position += 3
            continue
        match = (POWERSHELL_ASSIGNMENT if powershell else ASSIGNMENT).match(word)
        if match:
            variables[match["name"].lower()] = _expand(match["value"], variables)[0]
            position += 1
            continue
        break
    return words[position:]


def _change_directory(arguments, folder, variables, powershell):
    """La carpeta después de un cd / Set-Location (None si no se puede saber)."""
    arguments = [argument for argument in arguments if not REDIRECTION_PREFIX.match(argument)]
    if arguments and arguments[0].lower() in PATH_PARAMETERS:
        arguments = arguments[1:]
    if not arguments:
        return None if powershell else os.path.expanduser("~")
    target, unresolved = _expand(arguments[0], variables)
    if unresolved or target == "-":
        return None
    return to_native_path(target, folder, powershell=powershell)


def expand_variables(text, variables):
    """$X, ${X} y $env:X reemplazadas con las variables del comando o del entorno: (texto, nombres sin resolver)."""
    return _expand(text, variables)


def basename_of(token):
    """El último tramo de una ruta, con barras de Windows o de Git Bash."""
    return _basename(token)


def scan_commands(command, working_folder, powershell, find_in_words, skipped_commands=NON_EXECUTING_COMMANDS):
    """Recorre cada comando simple siguiendo la carpeta (cd, pushd, subshells) y las variables asignadas, y junta lo
    que devuelve find_in_words(palabras, carpeta, variables). Lo usan este hook, el de los guiones (script_hook.py) y
    el guardián de Reloop (hooks/reloop_live_edit_guard.py), que pasa skipped_commands vacío: un «echo > archivo» o un
    «git checkout» también escriben.

    ValueError si no se pueden leer las palabras del comando (comillas sin cerrar)."""
    tokens = _tokens(command, powershell)
    found, words, variables = [], [], {}
    folder, subshell_folders, pushed_folders = working_folder, [], []
    for token in tokens + [";"]:
        if token not in (SUBSHELL_OPEN, SUBSHELL_CLOSE) and not _is_separator(token):
            words.append(token)
            continue
        command_words = _take_assignments(words, variables, powershell)
        words = []
        if command_words:
            first = _basename(command_words[0]).lower()
            if first in CHANGE_DIRECTORY_COMMANDS:
                if first in PUSH_DIRECTORY_COMMANDS:
                    pushed_folders.append(folder)
                folder = _change_directory(command_words[1:], folder, variables, powershell)
            elif first in POP_DIRECTORY_COMMANDS:
                folder = pushed_folders.pop() if pushed_folders else None
            elif first not in skipped_commands:
                found += find_in_words(command_words, folder, variables)
        if token == SUBSHELL_OPEN:
            subshell_folders.append(folder)
        elif token == SUBSHELL_CLOSE and subshell_folders:
            folder = subshell_folders.pop()
    return found


def find_uploads(command, working_folder, powershell=False):
    """Las subidas del comando, cada una con su video resuelto o el problema que impide verificarla."""
    try:
        return scan_commands(command, working_folder, powershell, _uploads_in)
    except ValueError as error:
        return [Upload("comando", problem=f"no pude leer el comando ({error}): revisá las comillas")]


def mentions_upload(text):
    """¿El texto nombra una subida? Es el filtro rápido: lo demás pasa sin analizar."""
    lowered = text.lower()
    return (UPLOAD_ACTION in lowered and UPLOAD_MODULE in lowered) or (SCALE_SCRIPT in lowered and SCALE_UPLOAD_ACTION in lowered)


def _command_of(payload):
    tool_input = payload.get("tool_input")
    if tool_input is None:
        return ""
    if not isinstance(tool_input, dict) or not isinstance(tool_input.get("command", ""), str):
        raise ValueError(f"pre_upload_hook: «tool_input» no trae el comando como texto ({str(tool_input)[:80]})")
    return tool_input.get("command", "")


def _report(upload):
    """El motivo para bloquear esta subida, o None si se puede subir."""
    if upload.problem:
        return f"«{upload.origin}»: {upload.problem}"
    from checks import ERROR, load_cuts_manifest, looks_like_reel, probe_video, verify_reel
    from editorial_checks import check_editorial_report, check_joined_editorial, has_editorial_report
    from reel_contracts import find_cuts_manifest
    from terminal_report import Reporter
    try:
        info = probe_video(upload.video) if upload.skill != REEL_SKILL else None
        if info and not looks_like_reel(info):
            if has_editorial_report(upload.video):
                results = check_editorial_report(upload.video, upload.transcription)
            else:
                cuts_path = find_cuts_manifest(upload.video)
                if cuts_path is None:
                    return None
                results = check_joined_editorial(load_cuts_manifest(cuts_path), cuts_path, info["duration"])
        else:
            results, _ = verify_reel(upload.video, upload.transcription, director_sheets=False)
    except Exception as error:   # fallar cerrado: lo que no se pudo verificar no se sube
        return f"No pude verificar «{upload.video}»: {type(error).__name__}: {error}"
    if not any(result.status == ERROR for result in results):
        return None
    buffer = io.StringIO()
    reporter = Reporter(buffer)
    reporter.results(results)
    reporter.summary(results)
    return f"Verificación de «{upload.video}»:\n{buffer.getvalue()}"


def run(payload):
    """Devuelve (código de salida, mensaje para Claude)."""
    command = _command_of(payload)
    if not mentions_upload(command):
        return EXIT_ALLOW, ""
    powershell = payload.get("tool_name") == "PowerShell"
    reports = [report for report in map(_report, find_uploads(command, payload.get("cwd") or os.getcwd(), powershell)) if report]
    if not reports:
        return EXIT_ALLOW, ""
    return EXIT_BLOCK, f"{BLOCK_HEADER}\n\n" + "\n".join(reports) + f"\n{FIX_ADVICE}\n"


def main():
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    try:
        exit_code, message = run(json.loads(raw) if raw.strip() else {})
    except Exception as error:   # un error del hook nunca deja pasar una subida sin verificar (y no traba lo demás)
        if not mentions_upload(raw):
            return EXIT_ALLOW
        exit_code = EXIT_BLOCK
        message = f"{BLOCK_HEADER}\n\nEl hook no pudo revisar el comando ({type(error).__name__}: {error}).\n{FIX_ADVICE}\n"
    if message:
        sys.stderr.buffer.write(message.encode("utf-8", errors="replace"))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
