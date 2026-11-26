"""Transcribe videos o audios con el tiempo real de cada palabra (Parakeet del kit, en tu compu y sin internet).

Diferencias con transcribir.py del kit (que sigue estando, pero no conviene usar para editar):
- El fin de cada palabra es donde la voz se apaga, medido en el audio. El kit ponía el inicio de la palabra
  siguiente o, antes de una pausa, 0,30 s fijos (así se cortó «profesión» en la v2 de EXEN6302).
- El audio se parte para el modelo solo en silencios de verdad, nunca adentro de una palabra.
- Cada palabra trae su confianza («conf») y las dudosas se listan para marcarlas en el borrador.
- El glosario vive en el repo (y uno por persona en profiles/), así una actualización del kit no lo borra.

El .words.json tiene la misma forma que el del kit (más «conf»): sirve para reel.py, doom.py subir --transcripcion,
el motor kinético y el verificador.
"""
import io
import json
import os
import re
import shlex
import signal
import sys
import time
from dataclasses import dataclass, field

import repo_paths  # noqa: F401
from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402
from glossary import glossary_paths, load_glossaries  # noqa: E402
from terminal_report import SYMBOLS as SUMMARY_SYMBOLS, Reporter  # noqa: E402
from speech_model import load_recognizer  # noqa: E402
from settings import (AGENT_ENVIRONMENT_SIGNALS, AGENT_OVERRIDE_VARIABLE, DOUBTFUL_CONFIDENCE,  # noqa: E402
                      EXIT_CANCELLED, EXIT_FAILED, EXIT_OK, EXIT_TERMINATED, EXIT_USAGE, HEARTBEAT_SECONDS,
                      KIT_GLOSSARY_FILENAME, LEGACY_PROJECT_FILENAME, PERSON_GLOSSARY_SUFFIX, PERSON_NAME_PATTERN,
                      PROFILES_FOLDER, PROJECT_FILENAME, PROJECT_PERSON_KEY, REPO_GLOSSARY, TIME_DECIMALS, TOOL_NAME,
                      TOOL_VERSION)
from repo_paths import KIT_TOOLS_FOLDER, REPO_FOLDER  # noqa: E402
from transcriber import transcribe_file, write_outputs  # noqa: E402

use_utf8_output()

PROGRAM = "transcribe.py"
KIT_GLOSSARY = os.path.join(KIT_TOOLS_FOLDER, KIT_GLOSSARY_FILENAME)
FALSE_VALUES = ("", "0", "false")
STATUS_ORDER = (("error", "Con errores"), ("aviso", "Con avisos"), ("ok", "Hechos"))
ERROR_CODES = {"usage": "uso", "failed": "fallo_transcripcion", "cancelled": "cancelado", "model": "modelo"}
FILE_PROMPT = "¿Qué video o audio transcribo? (arrastralo acá o escribí la ruta): "
EPILOG = f"""ejemplos:
  python transcription/{PROGRAM} "2 Crudos/clip.mp4" --salida "3 Editados/clip"
  python transcription/{PROGRAM} "3 Editados/clip/clip_corte.mp4" --persona guido --json

sin archivos:
  Con una persona en la terminal, pregunta cuál transcribir. Sin terminal, con --no-input o bajo un agente,
  sale con 2 y dice qué falta.

qué escribe:
  <nombre>.txt               el texto
  <nombre>.words.json        cada palabra con start, end (donde la voz se apaga) y conf (confianza, 0 a 1)
  Por defecto al lado de cada archivo; con --salida, en esa carpeta. El archivo original nunca se toca.

glosario (si dos reglas chocan, gana la primera):
  profiles/<persona>.glossary.txt   la persona: --persona, o el «para:» de project.txt en la carpeta de salida
  transcription/glossary.txt        el del repo, para cualquier video
  ~/editar-con-ia/herramientas/glosario.txt   el del kit (se pisa al actualizar el kit)
  Para sumar una regla: python transcription/add_glossary_rule.py "mal | variante" "bien" [--persona NOMBRE]

códigos de salida:
  0    todo transcripto
  1    algún archivo no se pudo transcribir (los demás sí)
  2    uso incorrecto: falta el archivo, no existe, --salida no es una carpeta o --persona no es válida
  130  cancelado con Ctrl+C
  143  cortado por el sistema (SIGTERM)

uso desde agentes y scripts:
  --json imprime un solo documento JSON en stdout, también si falla ({{"ok": false, "error": {{"code": …}}}}).
  Bajo un agente (CLAUDECODE=1, AI_AGENT, CODEX_SESSION_ID…) nunca pregunta y la salida es plana;
  {AGENT_OVERRIDE_VARIABLE}=1 lo fuerza y {AGENT_OVERRIDE_VARIABLE}=0 lo apaga.
"""


class Interrupted(Exception):
    """Cortado por el sistema (SIGTERM): se limpia igual que con Ctrl+C y sale con exit_code."""

    def __init__(self, exit_code):
        super().__init__(exit_code)
        self.exit_code = exit_code


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], epilog=EPILOG)
    parser.add_argument("archivos", nargs="*", metavar="ARCHIVO", help="video o audio a transcribir (uno o más)")
    parser.add_argument("--salida", metavar="CARPETA",
                        help="dónde escribir el .txt y el .words.json (por defecto, al lado de cada archivo)")
    parser.add_argument("--persona", metavar="NOMBRE",
                        help="suma el glosario de esa persona (por defecto, el «para:» de project.txt)")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON en stdout (para scripts y agentes)")
    parser.add_argument("--no-input", action="store_true", help="nunca preguntar: si falta el archivo, sale con 2")
    add_standard_options(parser, PROGRAM, TOOL_VERSION)
    return parser


def is_agent_session(environment=None):
    environment = os.environ if environment is None else environment
    override = environment.get(AGENT_OVERRIDE_VARIABLE, "").strip().lower()
    if override in ("0", "false"):
        return False
    if override in ("1", "true"):
        return True
    for name, expected in AGENT_ENVIRONMENT_SIGNALS:
        value = environment.get(name, "").strip().lower()
        if value and (expected is None or value == expected):
            return True
    return False


def can_prompt(options, agent):
    if options.no_input or agent or options.json:
        return False
    if os.environ.get("CI", "").strip().lower() not in FALSE_VALUES or os.environ.get("TERM") == "dumb":
        return False
    return sys.stdin.isatty() and sys.stderr.isatty()


def ask_for_files(reporter, input_stream=None, prompt_stream=None):
    """Pregunta el archivo (por stderr, así stdout queda para los datos) hasta que exista. Ctrl+C cancela (130)."""
    input_stream = input_stream or sys.stdin
    prompt_stream = prompt_stream or sys.stderr
    while True:
        prompt_stream.write(FILE_PROMPT)
        prompt_stream.flush()
        answer = input_stream.readline()
        if not answer:
            raise UsageError("no llegó ningún archivo (se cerró la entrada)")
        path = answer.strip().strip("\"'")
        if path and os.path.isfile(path):
            reporter.line(f"✓ archivo › {path}", "ok")
            return [path]
        reporter.line(f"✘ no encuentro «{path}»: probá de nuevo (o Ctrl+C para salir)" if path
                      else "✘ escribí la ruta del video o audio", "error")


def project_file_in(folder):
    """El archivo del proyecto en esa carpeta: project.txt o, en proyectos anteriores, proyecto.txt (o None)."""
    for name in (PROJECT_FILENAME, LEGACY_PROJECT_FILENAME):
        path = os.path.join(folder, name)
        if os.path.exists(path):
            return path
    return None


def read_project_person(folder):
    """El «para:» del archivo del proyecto en esa carpeta (el de cada proyecto de «3 Editados») y el nombre de ese
    archivo, o (None, None)."""
    path = project_file_in(folder)
    if path is None:
        return None, None
    with open(path, encoding="utf-8") as project_file:
        for line in project_file:
            key, separator, value = line.partition(":")
            if separator and key.strip().lower() == PROJECT_PERSON_KEY and value.strip():
                return value.strip().lower(), os.path.basename(path)
    return None, None


def resolve_person(option, folder):
    """La persona del glosario y de dónde salió: --persona o el archivo del proyecto. UsageError si el nombre no sirve."""
    person, origin = (option.strip().lower(), "--persona") if option else read_project_person(folder)
    if person is None:
        return None, None
    if not re.match(PERSON_NAME_PATTERN, person):
        raise UsageError(f"--persona «{person}» no es un nombre de ficha válido (como en profiles/<nombre>.md: "
                         "letras minúsculas, números, - o _)")
    return person, origin


def validate(options):
    missing = [path for path in options.archivos if not os.path.isfile(path)]
    if missing:
        raise UsageError("no encuentro " + ", ".join(f"«{path}»" for path in missing) +
                         " (pasá la ruta entera y entre comillas)")
    if options.salida and os.path.exists(options.salida) and not os.path.isdir(options.salida):
        raise UsageError(f"--salida «{options.salida}» existe y no es una carpeta")


def equivalent_command(options):
    quote = (lambda text: f'"{text}"') if os.name == "nt" else shlex.quote
    parts = ["python", quote(f"transcription/{PROGRAM}")] + [quote(path) for path in options.archivos]
    if options.salida:
        parts += ["--salida", quote(options.salida)]
    if options.persona:
        parts += ["--persona", quote(options.persona)]
    return " ".join(parts)


@dataclass
class Run:
    """Lo que va pasando, para el resumen y para decir qué quedó hecho si se corta."""
    person: str = None
    person_origin: str = None
    glossaries: list = field(default_factory=list)
    glossary_problems: list = field(default_factory=list)
    done: list = field(default_factory=list)
    failed: list = field(default_factory=list)


def _relative(path):
    """Ruta para mostrar: relativa al repo si está adentro, con ~ si está en el home, y con un solo tipo de barra."""
    path = os.path.normpath(os.path.abspath(path))
    home = os.path.expanduser("~")
    for base, prefix in ((REPO_FOLDER, ""), (home, "~")):
        try:
            relative = os.path.relpath(path, base)
        except ValueError:   # otra unidad en Windows
            continue
        if not relative.startswith(".."):
            return os.path.join(prefix, relative) if prefix else relative
    return path


def _decimal(value, decimals=TIME_DECIMALS):
    """Número con coma decimal, como se lee en castellano."""
    return f"{value:.{decimals}f}".replace(".", ",")


def transcribe_all(options, reporter, run, plain_progress):
    paths = glossary_paths(run.person, PROFILES_FOLDER, REPO_GLOSSARY, KIT_GLOSSARY, PERSON_GLOSSARY_SUFFIX)
    rules, run.glossary_problems, run.glossaries = load_glossaries(paths)
    reporter.step("Cargando el modelo")
    try:
        recognizer = load_recognizer()
    except (RuntimeError, OSError) as error:
        raise RuntimeError(f"no pude cargar el modelo de transcripción: {error}") from error
    for path in options.archivos:
        name = os.path.basename(path)
        reporter.step(f"Transcribiendo {name}")
        last_beat = [time.monotonic()]

        def heartbeat(done, total, name=name, last_beat=last_beat):
            if plain_progress and time.monotonic() - last_beat[0] >= HEARTBEAT_SECONDS:
                reporter.line(f"    … {name}: tramo {done}/{total}")
                last_beat[0] = time.monotonic()

        try:
            transcription = transcribe_file(path, recognizer, rules, heartbeat)
            write_outputs(transcription, options.salida or os.path.dirname(os.path.abspath(path)))
            run.done.append(transcription)
        except (RuntimeError, OSError, ValueError) as error:
            run.failed.append((path, error))
    reporter.stop()


def print_transcriptions(run, stream):
    """Los datos de cada archivo (stdout): adónde quedó, el texto y las palabras dudosas."""
    for transcription in run.done:
        stream.write(f"{os.path.basename(transcription.source)} → {_relative(transcription.outputs['words'])} · "
                     f"{len(transcription.words)} palabras · {transcription.audio_seconds:.0f} s de audio en "
                     f"{_decimal(transcription.elapsed_seconds, 1)} s\n{transcription.text}\n")
        doubtful = transcription.doubtful
        if doubtful:
            stream.write(f"Dudosas ({len(doubtful)}, confianza menor a {_decimal(DOUBTFUL_CONFIDENCE)}): "
                         "revisalas en el borrador\n")
            for word in doubtful:
                stream.write(f"  {_decimal(word.start)} s  {word.text}  (confianza {_decimal(word.confidence)})\n")
        stream.write("\n")
    stream.flush()


@dataclass
class Outcome:
    name: str
    status: str
    detail: str


def outcomes(run):
    items = [Outcome(os.path.basename(path), "error", f"no se pudo transcribir: {error}") for path, error in run.failed]
    for transcription in run.done:
        notes = []
        if transcription.forced_chunks:
            notes.append(f"{len(transcription.forced_chunks)} tramo(s) sin silencio para cortar: revisá esas palabras")
        status = "aviso" if notes else "ok"
        detail = f"{len(transcription.words)} palabras, {len(transcription.doubtful)} dudosas"
        if transcription.glossary_replacements:
            detail += f", {transcription.glossary_replacements} corregidas por el glosario"
        items.append(Outcome(os.path.basename(transcription.source), status, "; ".join([detail] + notes)))
    items += [Outcome("Glosario", "aviso", problem) for problem in run.glossary_problems]
    return items


def report_outcomes(reporter, items):
    """El cierre agrupado por resultado: errores, avisos y hechos, cada grupo con su contador."""
    for status, title in STATUS_ORDER:
        group = [item for item in items if item.status == status]
        if group:
            reporter.line(f"\n{title} ({len(group)})", "bold")
            reporter.results(group, blank_line_before=False)


def summary_message(run):
    doubtful = sum(len(transcription.doubtful) for transcription in run.done)
    if run.failed:
        return f"{len(run.failed)} archivo(s) sin transcribir, {len(run.done)} listo(s)", "error"
    message = f"{len(run.done)} archivo(s) transcripto(s)"
    if doubtful:
        return message + f", {doubtful} palabra(s) dudosa(s) para revisar en el borrador", "aviso"
    return message + ", sin palabras dudosas", "ok"


def json_document(run, error=None):
    files = [{"entrada": transcription.source, "ok": True, "txt": transcription.outputs.get("txt"),
              "words": transcription.outputs.get("words"), "palabras": len(transcription.words),
              "segundos_de_audio": round(transcription.audio_seconds, TIME_DECIMALS),
              "segundos_de_trabajo": round(transcription.elapsed_seconds, TIME_DECIMALS),
              "tramos": len(transcription.chunks), "tramos_sin_silencio": len(transcription.forced_chunks),
              "reemplazos_del_glosario": transcription.glossary_replacements, "texto": transcription.text,
              "dudosas": [{"palabra": word.text, "inicio": round(word.start, TIME_DECIMALS),
                           "fin": round(word.end, TIME_DECIMALS), "confianza": round(word.confidence, 2)}
                          for word in transcription.doubtful]}
             for transcription in run.done]
    files += [{"entrada": path, "ok": False, "error": {"code": ERROR_CODES["failed"], "message": str(failure)}}
              for path, failure in run.failed]
    return {"ok": error is None and not run.failed, "version": TOOL_VERSION, "persona": run.person,
            "glosarios": run.glossaries, "avisos": run.glossary_problems, "archivos": files, "error": error}


def _cancel_on_break(signum, frame):
    raise KeyboardInterrupt


def _terminate(signum, frame):
    raise Interrupted(EXIT_TERMINATED)


def install_signal_handlers():
    signal.signal(signal.SIGTERM, _terminate)
    if hasattr(signal, "SIGBREAK"):   # Ctrl+Break en Windows: igual que Ctrl+C
        signal.signal(signal.SIGBREAK, _cancel_on_break)


def _done_so_far(run):
    if not run.done:
        return "no se escribió nada"
    return "quedaron escritos: " + ", ".join(_relative(transcription.outputs["words"]) for transcription in run.done)


def main(arguments=None):
    install_signal_handlers()
    arguments = sys.argv[1:] if arguments is None else arguments
    json_mode = "--json" in arguments
    agent = is_agent_session()
    plain = agent or json_mode
    reporter = Reporter(io.StringIO() if json_mode else sys.stderr, 1, force_plain=plain)
    run = Run()
    asked = False
    try:
        options = build_parser().parse_args(arguments)
        if not options.archivos:
            if not can_prompt(options, agent):
                raise UsageError("falta el video o audio a transcribir: "
                                 f"{PROGRAM} ARCHIVO [--salida CARPETA] [--persona NOMBRE]")
            if not plain:
                reporter.banner(f"{TOOL_NAME} · v{TOOL_VERSION}")
            options.archivos = ask_for_files(reporter)
            asked = True
        validate(options)
        first_folder = options.salida or os.path.dirname(os.path.abspath(options.archivos[0]))
        run.person, run.person_origin = resolve_person(options.persona, first_folder)
        if not plain and not asked:
            reporter.banner(f"{TOOL_NAME} · v{TOOL_VERSION}")
        reporter.total_steps = 1 + len(options.archivos)
        transcribe_all(options, reporter, run, plain_progress=not reporter.color)
    except UsageError as error:
        reporter.stop()
        if json_mode:
            print(json.dumps(json_document(run, {"code": ERROR_CODES["usage"], "message": str(error),
                                                 "ayuda": f"python transcription/{PROGRAM} --help"}), ensure_ascii=False))
        else:
            reporter.line(f"✘ {error}. Corré {PROGRAM} --help", "error")
        return EXIT_USAGE
    except (KeyboardInterrupt, Interrupted) as interruption:
        signal.signal(signal.SIGINT, signal.SIG_IGN)   # un segundo Ctrl+C no corta el aviso
        reporter.stop()
        code = interruption.exit_code if isinstance(interruption, Interrupted) else EXIT_CANCELLED
        message = f"cancelado: {_done_so_far(run)}"
        if json_mode:
            print(json.dumps(json_document(run, {"code": ERROR_CODES["cancelled"], "message": message}), ensure_ascii=False))
        else:
            reporter.line(f"\n✘ {message}", "error")
        return code
    except RuntimeError as error:
        reporter.stop()
        if json_mode:
            print(json.dumps(json_document(run, {"code": ERROR_CODES["model"], "message": str(error)}), ensure_ascii=False))
        else:
            reporter.line(f"✘ {error}", "error")
        return EXIT_FAILED

    if json_mode:
        print(json.dumps(json_document(run), ensure_ascii=False))
    else:
        print_transcriptions(run, sys.stdout)
        report_outcomes(reporter, outcomes(run))
        if run.person:
            origin = f" (de {run.person_origin})" if run.person_origin else ""
            reporter.line(f"Persona: {run.person}{origin} · glosarios: " +
                          ", ".join(_relative(path) for path in run.glossaries))
        message, style = summary_message(run)
        if agent:   # bajo un agente, una línea: el recuadro es decoración que se paga en tokens
            reporter.line(f"\n{SUMMARY_SYMBOLS[style]} {message}")
        else:
            reporter.box(message, style)
        if asked:
            reporter.line("$ Comando equivalente:", "dim")
            reporter.line(f"    {equivalent_command(options)}")
    return EXIT_FAILED if run.failed else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
