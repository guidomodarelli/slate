"""Ordena los proyectos de «3 Editados»: una carpeta por versión, con todo lo que la acompaña.

Mueve (nunca borra ni pisa) los archivos sueltos de cada versión a `<proyecto>/vN/` y los cortes y transcripciones de los
crudos a `<proyecto>/cortes/`, y reescribe las rutas que guardan las listas de cortes, las pausas y los informes para
que sigan encontrando todo. Sin --apply solo muestra el plan.
"""
import json
import os
import sys
from collections import Counter

import cutting_paths  # noqa: F401
from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402
from cli_support import (Interrupted, display_path, fail, ignore_second_interrupt, install_signal_handlers,  # noqa: E402
                         make_reporter)
from cut_settings import (EXIT_CANCELLED, EXIT_FAILED, EXIT_OK, EXIT_USAGE, ORGANIZE_LISTED_PER_FOLDER,  # noqa: E402
                          ORGANIZE_TOOL_NAME, ORGANIZE_TOOL_VERSION)
from project_migration import apply_plan, plan_project, plan_projects  # noqa: E402
from reel_contracts import EDITED_FOLDER, relative_path  # noqa: E402
from terminal_report import SYMBOLS as SUMMARY_SYMBOLS  # noqa: E402
from thresholds import REVIEW_FOLDER  # noqa: E402

use_utf8_output()

PROGRAM = "organize_projects.py"
EPILOG = f"""ejemplos:
  python cutting/{PROGRAM}                                     el plan de todos los proyectos de «3 Editados» (no toca nada)
  python cutting/{PROGRAM} "3 Editados/Multitas-descargo"      el plan de un solo proyecto
  python cutting/{PROGRAM} --apply --delete-check-folders      ordena todo y borra las carpetas check-XXXXXX de pruebas

cómo queda cada proyecto:
  project.txt y los planes (*.py)   en la raíz del proyecto
  cortes/                           transcripciones y cortes de los crudos, con sus acompañantes
  vN/                               reel_vN.mp4 con todos sus acompañantes, su carpeta .work y su review/
  <pieza>/vN/                       lo mismo si el proyecto tiene varias piezas (gancho-1/v12/)
  pieces/vN/                        las piezas (hook1_vN.mp4, body_vN.mp4…) de esa versión; pieces/old/ va a vN/old/

qué no hace:
  Nunca borra ni pisa un archivo y no toca «2 Crudos». Lo que no sabe clasificar se queda donde está y se lista. Si un
  grupo (una versión, un corte) chocaría con algo que ya existe, ese grupo entero se queda y se informa. Correrlo de
  nuevo sobre un proyecto ya ordenado no hace nada. Las carpetas check-XXXXXX (pruebas del verificador) solo se
  borran con --delete-check-folders.

códigos de salida:
  0    plan mostrado u orden aplicado
  1    algo chocó (un grupo no se movió) o falló al aplicar
  2    uso incorrecto (la carpeta no existe)
  130  cancelado
"""


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], epilog=EPILOG)
    parser.add_argument("carpeta", metavar="CARPETA", nargs="?",
                        help="«3 Editados» (todos sus proyectos) o la carpeta de un proyecto (por defecto, «3 Editados» del repo)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="solo muestra el plan (es lo que hace si no pasás --apply)")
    mode.add_argument("--apply", action="store_true", help="mueve los archivos y reescribe las rutas")
    parser.add_argument("--delete-check-folders", action="store_true",
                        help="con --apply, borra las carpetas check-XXXXXX de pruebas (sin esto solo se listan)")
    parser.add_argument("--verbose", action="store_true", help="lista cada archivo que se mueve, no solo cada carpeta de destino")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON en stdout")
    add_standard_options(parser, PROGRAM, ORGANIZE_TOOL_VERSION)
    return parser


def default_edited_folder():
    return os.path.join(cutting_paths.REPO_FOLDER, EDITED_FOLDER)


def build_plans(folder):
    """(plans, edited folder): «3 Editados» da un plan por proyecto; cualquier otra carpeta es un proyecto."""
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder):
        raise UsageError(f"no existe la carpeta «{folder}»")
    return plan_projects(folder) if os.path.basename(folder) == EDITED_FOLDER else [plan_project(folder)]


def destination_counts(plan):
    """{carpeta de destino relativa al proyecto: [archivos, carpetas]}; la review/ cuenta en su versión."""
    counts = {}
    for move in plan.moves:
        destination = os.path.dirname(move.target)
        if os.path.basename(destination) == REVIEW_FOLDER:
            destination = os.path.dirname(destination)
        entry = counts.setdefault(relative_path(destination, plan.folder), [0, 0])
        entry[1 if move.is_folder else 0] += 1
    return counts


def plan_as_json(plan, deleted=()):
    return {"proyecto": plan.name, "movimientos": len(plan.moves), "rutas_reescritas": len(plan.rewrites),
            "destinos": {name: {"archivos": files, "carpetas": folders}
                         for name, (files, folders) in sorted(destination_counts(plan).items())},
            "sin_clasificar": plan.unclassified, "conflictos": [{"grupo": group, "motivo": reason}
                                                                for group, reason in plan.conflicts],
            "pruebas_check": [relative_path(path, plan.folder) for path in plan.check_folders],
            "pruebas_borradas": [relative_path(path, plan.folder) for path in deleted],
            "json_ilegibles": plan.unreadable}


def _plural(count, singular, plural):
    return f"{count} {singular if count == 1 else plural}"


def print_plan(reporter, plan, applied, verbose, deleted=()):
    """El plan (o lo hecho) de un proyecto: una línea por carpeta de destino y lo que no se movió."""
    verb = "movido" if applied else "se mueve"
    reporter.line(f"\n{plan.name}", "title")
    if plan.is_empty and not plan.conflicts:
        reporter.line(f"  {SUMMARY_SYMBOLS['ok']} ya está ordenado")
    for name, (files, folders) in sorted(destination_counts(plan).items()):
        extra = f" + {_plural(folders, 'carpeta', 'carpetas')}" if folders else ""
        reporter.line(f"  {SUMMARY_SYMBOLS['ok']} {name}/  {_plural(files, 'archivo', 'archivos')}{extra} ({verb})")
    if verbose:
        for move in plan.moves:
            reporter.line(f"      {relative_path(move.source, plan.folder)}  →  {relative_path(move.target, plan.folder)}", "info")
    if plan.rewrites:
        reporter.line(f"  {SUMMARY_SYMBOLS['info']} {_plural(len(plan.rewrites), 'archivo JSON con rutas', 'archivos JSON con rutas')} "
                      f"{'reescritas' if applied else 'a reescribir'}")
    for group, reason in plan.conflicts:
        reporter.line(f"  {SUMMARY_SYMBOLS['error']} no se mueve {group}: {reason}", "error")
    for path in plan.unreadable:
        reporter.line(f"  {SUMMARY_SYMBOLS['aviso']} no pude leer {path}: sus rutas quedan como estaban", "aviso")
    for path in plan.check_folders:
        reporter.line(f"  {SUMMARY_SYMBOLS['aviso']} {relative_path(path, plan.folder)}/ es de pruebas: "
                      f"{'borrada' if path in deleted else 'para borrar con --delete-check-folders'}", "aviso")
    if plan.unclassified:
        reporter.line(f"  {SUMMARY_SYMBOLS['aviso']} {_plural(len(plan.unclassified), 'archivo sin clasificar se queda', 'archivos sin clasificar se quedan')} donde está", "aviso")
        by_folder = {}
        for path in plan.unclassified:
            by_folder.setdefault(os.path.dirname(path) or ".", []).append(os.path.basename(path))
        for folder, names in sorted(by_folder.items()):
            shown = names if verbose else names[:ORGANIZE_LISTED_PER_FOLDER]
            rest = len(names) - len(shown)
            reporter.line(f"      {folder}/: {', '.join(shown)}" + (f" y {rest} más" if rest else ""), "info")


def main(arguments=None):
    install_signal_handlers()
    arguments = sys.argv[1:] if arguments is None else arguments
    reporter, json_mode, agent = make_reporter(arguments, 3)
    document = {"ok": True, "version": ORGANIZE_TOOL_VERSION}
    try:
        options = build_parser().parse_args(arguments)
        if options.delete_check_folders and not options.apply:
            raise UsageError("--delete-check-folders va con --apply")
        if reporter.color:
            reporter.banner(f"{ORGANIZE_TOOL_NAME} · v{ORGANIZE_TOOL_VERSION}")
        reporter.step("Leer los proyectos")
        plans = build_plans(options.carpeta or default_edited_folder())
        deleted = {}
        if options.apply:
            reporter.step("Mover los archivos y reescribir las rutas")
            for plan in plans:
                deleted[plan.name] = apply_plan(plan, options.delete_check_folders)
        reporter.stop()
    except UsageError as error:
        return fail(reporter, json_mode, document, "uso", f"{error}. Corré {PROGRAM} --help", EXIT_USAGE, PROGRAM)
    except (OSError, ValueError) as error:
        return fail(reporter, json_mode, document, "fallo", f"no pude ordenar los proyectos: {error}. Lo ya movido se "
                    "conserva: corrélo de nuevo para seguir", EXIT_FAILED, PROGRAM)
    except (KeyboardInterrupt, Interrupted) as interruption:
        ignore_second_interrupt()
        code = interruption.exit_code if isinstance(interruption, Interrupted) else EXIT_CANCELLED
        return fail(reporter, json_mode, document, "cancelado", "cancelado: lo ya movido se conserva; corrélo de nuevo "
                    "para seguir", code, PROGRAM)

    conflicts = sum(len(plan.conflicts) for plan in plans)
    document.update({"aplicado": options.apply, "proyectos": [plan_as_json(plan, deleted.get(plan.name, ())) for plan in plans]})
    document["ok"] = not conflicts
    if json_mode:
        print(json.dumps(document, ensure_ascii=False))
        return EXIT_FAILED if conflicts else EXIT_OK
    for plan in plans:
        print_plan(reporter, plan, bool(options.apply), options.verbose, deleted.get(plan.name, ()))
    moves = sum(len(plan.moves) for plan in plans)
    rewrites = sum(len(plan.rewrites) for plan in plans)
    left = sum(len(plan.unclassified) for plan in plans)
    checks = sum(len(plan.check_folders) for plan in plans)
    summary = (f"{_plural(moves, 'elemento', 'elementos')} {'movidos' if options.apply else 'a mover'}, "
               f"{_plural(rewrites, 'JSON', 'JSON')} con rutas {'reescritas' if options.apply else 'a reescribir'}, "
               f"{left} sin clasificar, {_plural(conflicts, 'conflicto', 'conflictos')}")
    if checks:
        summary += f", {_plural(checks, 'carpeta de pruebas', 'carpetas de pruebas')} " + \
                   ("borradas" if options.apply and options.delete_check_folders else "sin borrar")
    if not options.apply:
        summary += ". Simulación: no se tocó nada; para aplicar, --apply"
    style = "error" if conflicts else "aviso" if left or (checks and not options.delete_check_folders) else "ok"
    if agent:
        reporter.line(f"{SUMMARY_SYMBOLS[style]} {summary}")
    else:
        reporter.box(summary, style)
    return EXIT_FAILED if conflicts else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
