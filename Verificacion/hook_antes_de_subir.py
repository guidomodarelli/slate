"""Hook de Claude Code (PreToolUse): antes de cada «doom.py subir» verifica el video con verificar_reel.

Si encuentra errores (una palabra cortada en un corte o al final, formato, peso) bloquea la subida con el código 2
y le explica a Claude qué corregir. Si el video está bien, deja pasar la subida sin decir nada.
"""
import io
import json
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# El hook corre antes de CADA comando: los módulos pesados (numpy, PIL) se cargan solo si es una subida a DOOM.
UPLOAD_SCRIPT = "doom.py"
UPLOAD_ACTION = "subir"
TRANSCRIPTION_FLAG = "--transcripcion"
CHANGE_DIRECTORY_COMMANDS = {"cd", "set-location", "pushd"}
SHELL_SEPARATORS = {"&&", "||", ";", "|", "&", "|&"}
GIT_BASH_DRIVE_PATH = re.compile(r"^/([a-zA-Z])(/.*)?$")
EXIT_ALLOW = 0
EXIT_BLOCK = 2


def to_native_path(path, base_folder):
    """Convierte rutas de Git Bash (/c/Users/...) y ~ a rutas de Windows, y las resuelve desde base_folder."""
    path = path.strip().strip('"').strip("'")
    if path.startswith("$HOME"):
        path = "~" + path[len("$HOME"):]
    path = os.path.expanduser(path)
    drive_match = GIT_BASH_DRIVE_PATH.match(path)
    if drive_match and os.name == "nt":
        path = f"{drive_match.group(1).upper()}:{drive_match.group(2) or '/'}"
    if not os.path.isabs(path):
        path = os.path.join(base_folder, path)
    return os.path.normpath(path)


def _tokens(command, powershell):
    if powershell:
        return [token.strip('"').strip("'") for token in shlex.split(command, posix=False)]
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|")
    lexer.whitespace_split = True
    return list(lexer)


def find_uploads(command, working_folder, powershell=False):
    """Busca cada «doom.py subir <video> … --transcripcion <archivo>» y devuelve [(video, transcripción)]."""
    try:
        tokens = _tokens(command, powershell)
    except ValueError:
        return []
    uploads = []
    folder = working_folder
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.lower() in CHANGE_DIRECTORY_COMMANDS and index + 1 < len(tokens) and tokens[index + 1] not in SHELL_SEPARATORS:
            folder = to_native_path(tokens[index + 1], folder)
            index += 2
            continue
        if os.path.basename(token).lower() == UPLOAD_SCRIPT and index + 1 < len(tokens) and tokens[index + 1] == UPLOAD_ACTION:
            video, transcription = None, None
            position = index + 2
            while position < len(tokens) and tokens[position] not in SHELL_SEPARATORS:
                argument = tokens[position]
                if argument.startswith("--"):
                    if argument == TRANSCRIPTION_FLAG and position + 1 < len(tokens):
                        transcription = to_native_path(tokens[position + 1], folder)
                    position += 2
                    continue
                if video is None and not argument[:1].isdigit():
                    video = to_native_path(argument, folder)
                position += 1
            if video:
                uploads.append((video, transcription))
            index = position
            continue
        index += 1
    return uploads


def run(payload):
    """Devuelve (código de salida, mensaje para Claude)."""
    command = payload.get("tool_input", {}).get("command", "")
    if UPLOAD_SCRIPT not in command or UPLOAD_ACTION not in command:
        return EXIT_ALLOW, ""
    from chequeos import ERROR, verify_reel
    from informe import Reporter
    powershell = payload.get("tool_name") == "PowerShell"
    uploads = find_uploads(command, payload.get("cwd") or os.getcwd(), powershell)
    reports = []
    for video, transcription in uploads:
        if not os.path.exists(video):
            continue
        buffer = io.StringIO()
        reporter = Reporter(buffer)
        try:
            results, _ = verify_reel(video, transcription)
        except (RuntimeError, OSError, KeyError, ValueError) as error:
            reports.append(f"No pude verificar «{video}»: {error}")
            continue
        if any(result.status == ERROR for result in results):
            reporter.results(results)
            reporter.summary(results)
            reports.append(f"Verificación de «{video}»:\n{buffer.getvalue()}")
    if not reports:
        return EXIT_ALLOW, ""
    message = ("Subida a DOOM bloqueada por la verificación automática (Verificacion/hook_antes_de_subir.py).\n\n"
               + "\n".join(reports)
               + "\nCorregí el problema en una versión nueva del video, verificala con Verificacion/verificar_reel.py "
                 "y volvé a subirla.\n")
    return EXIT_BLOCK, message


def main():
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return EXIT_ALLOW
    exit_code, message = run(payload)
    if message:
        sys.stderr.buffer.write(message.encode("utf-8", errors="replace"))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
