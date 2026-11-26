"""Revisa que el kit de Emi instalado sea el que se probó con slate y que sus skills hayan quedado sanas.

slate usa partes del kit: el hook copia la gramática de «doom.py subir» y de «escala.py», la transcripción usa ff.py y
el modelo, emi_classic usa reel.py y las reglas de las skills dependen de cómo el instalador conserva «Mis reglas».
Cuando el kit se actualiza, este comando dice qué cambió y qué revisar de slate por cada cosa. Después de revisarlo,
--anotar guarda el kit de hoy como el probado. También compara cada skill instalada con su copia del instalador y,
con --reparar, saca el texto que el instalador le repite al final a feedback-doom (K1 del registro).
"""
import json
import os
import sys
import time
from dataclasses import asdict, dataclass

KIT_CHECK_FOLDER = os.path.dirname(os.path.abspath(__file__))
REPO_FOLDER = os.path.dirname(KIT_CHECK_FOLDER)
for _folder in ("transcription", "verification"):
    sys.path.insert(0, os.path.join(REPO_FOLDER, _folder))

import kit_state  # noqa: E402
import skill_copies  # noqa: E402
from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402
from settings import AGENT_ENVIRONMENT_SIGNALS  # noqa: E402
from terminal_report import Reporter  # noqa: E402

PROGRAM = "check_kit.py"
TOOL_VERSION = "1.0.0"
TESTED_KIT_FILE = os.path.join(KIT_CHECK_FOLDER, "tested_kit.json")
DEFAULT_SKILLS_FOLDER = os.path.join(os.path.expanduser("~"), ".claude", "skills")
AGENT_OVERRIDE_VARIABLE = "KIT_CHECK_AGENT"
EXIT_OK, EXIT_PROBLEMS, EXIT_USAGE, EXIT_CANCELLED = 0, 1, 2, 130
TOTAL_STEPS = 3
OK, WARNING, ERROR = "ok", "aviso", "error"
DATE_FORMAT = "%Y-%m-%d"


@dataclass
class Finding:
    name: str
    status: str
    detail: str
    blocking: bool = True      # con --check, un aviso que no frena (por ejemplo, una compu sin el kit)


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


def check_version(tested, kit_home):
    installed = kit_state.installed_version(kit_home)
    if installed is None:
        return [], None
    if installed == tested["version"]:
        return [Finding("versión", OK, f"{installed}, la misma con la que se probó slate ({tested['tested_on']})")], installed
    return [Finding("versión", WARNING, f"instalado {installed}; slate se probó con {tested['version']} "
                                        f"({tested['tested_on']}). Revisá lo de abajo y después corré "
                                        f"{PROGRAM} --anotar")], installed


def check_files(tested, kit_home, work_folder):
    changes = kit_state.changes_since_tested(tested, kit_home, work_folder)
    if not changes:
        tracked = len(tested["files"]) + len(tested["packages"])
        return [Finding("archivos y paquetes", OK, f"los {tracked} que usa slate están igual que cuando se probó")]
    return [Finding(change.what, WARNING, f"{change.detail}. Revisá: {change.review}") for change in changes]


def check_skills(comparisons, repaired):
    if not comparisons:
        return [Finding("skills", WARNING, "no está «instalador/skills» en la carpeta: no se pudieron comparar",
                        blocking=False)]
    findings = []
    for comparison in comparisons:
        if comparison.skill in repaired:
            findings.append(Finding(comparison.skill, OK, f"reparada: {comparison.detail}. Copia de antes en "
                                                          f"{repaired[comparison.skill]}"))
        elif comparison.outcome == skill_copies.DUPLICATED_TAIL:
            findings.append(Finding(comparison.skill, ERROR, f"{comparison.detail}. Corré {PROGRAM} --reparar"))
        elif comparison.outcome == skill_copies.DIFFERENT:
            findings.append(Finding(comparison.skill, WARNING, f"{comparison.detail}: mirá qué cambió antes de usarla"))
        elif comparison.outcome == skill_copies.NOT_INSTALLED:
            findings.append(Finding(comparison.skill, WARNING, comparison.detail))
    same = sum(comparison.outcome == skill_copies.SAME for comparison in comparisons)
    if same:
        findings.insert(0, Finding("skills", OK, f"{same} de {len(comparisons)} iguales a su copia del instalador"))
    return findings


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], epilog=(
        "ejemplos:\n"
        f"  python kit-check/{PROGRAM}             qué cambió del kit desde que se probó slate\n"
        f"  python kit-check/{PROGRAM} --reparar   saca el texto repetido de una skill (K1)\n"
        f"  python kit-check/{PROGRAM} --anotar    después de revisar, el kit de hoy pasa a ser el probado\n\n"
        "códigos de salida:\n  0  todo igual (o, sin --check, solo avisos)\n  1  con --check: algo cambió o una skill "
        "quedó mal\n  2  uso incorrecto\n  130  cancelado"))
    parser.add_argument("--check", action="store_true", help="sale con 1 si algo cambió o si una skill quedó mal")
    parser.add_argument("--anotar", action="store_true",
                        help="guarda la versión, las huellas y los paquetes de hoy como los probados (después de revisar)")
    parser.add_argument("--reparar", action="store_true",
                        help="saca de las skills el texto que les repitió el instalador (guarda antes una copia)")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON por la salida, sin decoración")
    parser.add_argument("--kit", default=kit_state.KIT_HOME, metavar="CARPETA",
                        help="dónde está instalado el kit (por defecto ~/editar-con-ia)")
    parser.add_argument("--carpeta", default=None, metavar="CARPETA",
                        help="la carpeta de trabajo, con instalador/ (por defecto la que anotó el kit al instalarse "
                             "en .instalado; si no, la de este repo)")
    parser.add_argument("--skills", default=DEFAULT_SKILLS_FOLDER, metavar="CARPETA",
                        help="las skills instaladas (por defecto ~/.claude/skills)")
    parser.add_argument("--probado", default=TESTED_KIT_FILE, metavar="ARCHIVO",
                        help="el kit con el que se probó slate (por defecto kit-check/tested_kit.json)")
    add_standard_options(parser, PROGRAM, TOOL_VERSION)
    return parser


def record(tested, options):
    """Guarda el kit de hoy como el probado (escritura atómica) y lo devuelve."""
    updated = kit_state.record_current(tested, time.strftime(DATE_FORMAT), options.kit, options.carpeta)
    temporary = options.probado + ".tmp"
    with open(temporary, "w", encoding="utf-8", newline="\n") as target:
        target.write(json.dumps(updated, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary, options.probado)
    return updated


def run(options, reporter):
    tested = kit_state.load_tested(options.probado)
    reporter.step("Versión del kit")
    if kit_state.installed_version(options.kit) is None:
        return [Finding("kit", WARNING, f"no está instalado en «{options.kit}»: no hay nada que comparar",
                        blocking=False)], None
    recorded = None
    if options.anotar:
        tested = record(tested, options)
        recorded = tested["version"]
    version_findings, _ = check_version(tested, options.kit)
    reporter.step("Archivos y paquetes del kit que usa slate")
    file_findings = check_files(tested, options.kit, options.carpeta)
    reporter.step("Skills del kit contra su copia del instalador")
    comparisons = skill_copies.compare_all(options.carpeta, options.skills)
    repaired = {}
    if options.reparar:
        for comparison in comparisons:
            if comparison.outcome == skill_copies.DUPLICATED_TAIL:
                repaired[comparison.skill] = skill_copies.repair(comparison, options.skills, options.kit)
    return version_findings + file_findings + check_skills(comparisons, repaired), recorded


def main(arguments=None):
    use_utf8_output()
    try:
        options = build_parser().parse_args(arguments)
        # Desde un worktree o un clon no está instalador/ (git lo ignora): vale la carpeta donde se instaló el kit
        options.carpeta = options.carpeta or kit_state.installed_work_folder(options.kit) or REPO_FOLDER
        for label, folder in (("--kit", options.kit), ("--carpeta", options.carpeta)):
            if not os.path.isdir(folder):
                raise UsageError(f"{label} «{folder}» no es una carpeta")
    except UsageError as error:
        raw_arguments = sys.argv[1:] if arguments is None else arguments
        if "--json" in raw_arguments:
            print(json.dumps({"ok": False, "error": {"code": "usage", "message": str(error)}}, ensure_ascii=False))
        sys.stderr.write(f"✘ {error}. Corré {PROGRAM} --help\n")
        return EXIT_USAGE
    plain = options.json or is_agent_session()
    reporter = Reporter(sys.stderr if options.json else sys.stdout, TOTAL_STEPS, force_plain=plain)
    try:
        if not options.json:
            reporter.banner(f"Kit de Emi contra slate · {PROGRAM} {TOOL_VERSION}")
        findings, recorded = run(options, reporter)
    except KeyboardInterrupt:
        reporter.stop()
        sys.stderr.write("✘ Cancelado: no se cambió nada\n")
        return EXIT_CANCELLED
    except (OSError, ValueError) as error:
        reporter.stop()
        if options.json:
            print(json.dumps({"ok": False, "error": {"code": "failed", "message": str(error)}}, ensure_ascii=False))
        else:
            reporter.fatal(f"{PROGRAM}: {error}")
        return EXIT_PROBLEMS
    reporter.stop()
    problems = [finding for finding in findings if finding.status != OK]
    if options.json:
        print(json.dumps({"ok": not problems, "findings": [asdict(finding) for finding in findings],
                          "recorded_version": recorded}, ensure_ascii=False))
    else:
        reporter.results(findings)
        if recorded:
            reporter.line(f"✔ {os.path.relpath(options.probado, REPO_FOLDER)}: slate queda probado con el kit {recorded}", OK)
        errors = sum(finding.status == ERROR for finding in problems)
        if errors:
            reporter.box(f"{errors} skill(s) del kit quedaron mal: corré {PROGRAM} --reparar", ERROR)
        elif problems:
            reporter.box(f"{len(problems)} cosa(s) del kit cambiaron: revisalas antes de editar", WARNING)
        else:
            reporter.box("El kit es el mismo con el que se probó slate", OK)
    blocking = any(finding.blocking for finding in problems)
    return EXIT_PROBLEMS if options.check and blocking else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
