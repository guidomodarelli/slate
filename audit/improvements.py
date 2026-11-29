"""Registro de mejoras: valida audit/improvements.json y genera audit/IMPROVEMENTS.md.

El JSON es la fuente única. Cada sesión que cambia algo del flujo suma o actualiza una entrada (qué, por qué, cómo se
comprobó, commit) y corre este script para regenerar el Markdown. Con --check no escribe nada: sale con 1 si el JSON
tiene errores o si el Markdown no está al día (lo usa la prueba del registro).
"""
import argparse
import io
import json
import os
import re
import sys
from collections import Counter

REGISTRY_FOLDER = os.path.dirname(os.path.abspath(__file__))
REPO_FOLDER = os.path.dirname(REGISTRY_FOLDER)
DEFAULT_REGISTRY = os.path.join(REGISTRY_FOLDER, "improvements.json")
DEFAULT_MARKDOWN = os.path.join(REGISTRY_FOLDER, "IMPROVEMENTS.md")
PROGRAM = "improvements.py"
TOOL_VERSION = "1.0.0"
SCHEMA_VERSION = 1
EXIT_OK, EXIT_PROBLEMS, EXIT_USAGE = 0, 1, 2
TEMPORARY_SUFFIX = ".tmp"

STATUSES = {"done": "Hecho", "in_progress": "En curso", "pending": "Pendiente", "discarded": "Descartado"}
IMPACTS = {"high": "alto", "medium": "medio", "low": "bajo"}
AREAS = {"transcription": "Transcripción", "cutting": "Corte", "sound": "Sonido", "visual_review": "Revisión visual",
         "verification": "Verificación", "kinetic_engine": "Motor kinético", "styles": "Estilos y assets",
         "tests": "Pruebas", "repo": "Repo"}
REQUIRED_FIELDS = ("id", "title", "area", "impact", "status", "source", "evidence")
DONE_FIELDS = ("date", "verified_by")
ID_PATTERN = re.compile(r"^[A-Z]\d+$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
COMMIT_PATTERN = re.compile(r"^[0-9a-f]{7,40}$")
PLACEHOLDER_MARK = "<"
# Carpetas que git ignora y se rearman solas: en un clon nuevo no existen y no es un error que el registro las nombre
REGENERATED_PATHS = ("audit/outputs/",)     # la arma audit/repro/run_all.py
NO_COMMIT_YET = "sin commit todavía"

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def load_registry(path):
    with open(path, encoding="utf-8") as registry_file:
        try:
            return json.load(registry_file)
        except json.JSONDecodeError as error:
            raise ValueError(f"{os.path.basename(path)} no es un JSON válido: {error.msg} (línea {error.lineno}, "
                             f"columna {error.colno})") from error


def validate(registry, repo_folder=REPO_FOLDER):
    """Lista de problemas del registro (vacía si está bien)."""
    problems = []
    if registry.get("schema_version") != SCHEMA_VERSION:
        problems.append(f"schema_version tiene que ser {SCHEMA_VERSION}")
    items = registry.get("items")
    if not isinstance(items, list) or not items:
        return problems + ["«items» tiene que ser una lista con al menos una mejora"]
    identifiers = Counter(item.get("id") for item in items if isinstance(item, dict))
    for index, item in enumerate(items):
        label = f"items[{index}] ({item.get('id', 'sin id')})" if isinstance(item, dict) else f"items[{index}]"
        if not isinstance(item, dict):
            problems.append(f"{label}: tiene que ser un objeto")
            continue
        problems += [f"{label}: falta «{field}»" for field in REQUIRED_FIELDS if not item.get(field)]
        if item.get("id") and not ID_PATTERN.match(item["id"]):
            problems.append(f"{label}: el id tiene que ser una letra mayúscula y un número (T1, C2…)")
        if identifiers[item.get("id")] > 1:
            problems.append(f"{label}: el id está repetido")
        for field, allowed in (("area", AREAS), ("impact", IMPACTS), ("status", STATUSES)):
            if item.get(field) and item[field] not in allowed:
                problems.append(f"{label}: «{field}» vale «{item[field]}»; tiene que ser uno de {', '.join(allowed)}")
        if item.get("status") == "done":
            problems += [f"{label}: una mejora hecha necesita «{field}»" for field in DONE_FIELDS if not item.get(field)]
            if "commit" not in item:
                problems.append(f"{label}: una mejora hecha necesita «commit» (null si todavía no se commiteó)")
        if item.get("date") and not DATE_PATTERN.match(item["date"]):
            problems.append(f"{label}: «date» tiene que ser AAAA-MM-DD")
        if item.get("commit") and not COMMIT_PATTERN.match(item["commit"]):
            problems.append(f"{label}: «commit» tiene que ser el hash del commit (7 a 40 caracteres hexadecimales)")
        problems += [f"{label}: depende de «{dependency}», que no está en el registro"
                     for dependency in item.get("depends_on", []) if dependency not in identifiers]
        if item.get("status") == "done":
            problems += [f"{label}: nombra «{path}», que no existe en el repo"
                         for path in item.get("files", []) if not os.path.exists(os.path.join(repo_folder, path))]
    for pair in registry.get("renamed_paths", []):
        if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(part, str) for part in pair)):
            problems.append(f"renamed_paths: {pair!r} tiene que ser [antes, ahora]")
        elif (PLACEHOLDER_MARK not in pair[1] and pair[1] not in REGENERATED_PATHS
              and not os.path.exists(os.path.join(repo_folder, pair[1]))):
            problems.append(f"renamed_paths: «{pair[1]}» no existe en el repo")
    return problems


def _cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def _impact_order(item):
    return list(IMPACTS).index(item["impact"]), item["id"]


def render(registry):
    """El Markdown del registro (mismo resultado para el mismo JSON)."""
    items = registry["items"]
    by_status = {status: [item for item in items if item["status"] == status] for status in STATUSES}
    done = sorted(by_status["done"], key=lambda item: (item["date"], item["id"]))
    without_commit = sum(1 for item in done if not item.get("commit"))
    open_items = by_status["in_progress"] + by_status["pending"]
    impact_counts = Counter(item["impact"] for item in open_items)
    lines = [
        "# Registro de mejoras de slate",
        "",
        "> Se genera desde [`improvements.json`](improvements.json) con `python audit/improvements.py`: no se edita a "
        "mano. El detalle de la auditoría del 26/11/2026 (hallazgos 1 a 17, con reproducciones) está en "
        "[`REPORT.md`](REPORT.md).",
        "",
        f"**Resumen:** {len(done)} hechas ({without_commit} {NO_COMMIT_YET}) · {len(by_status['in_progress'])} en curso · "
        f"{len(by_status['pending'])} pendientes (" +
        ", ".join(f"{IMPACTS[impact]} {impact_counts.get(impact, 0)}" for impact in IMPACTS) + ").",
        "",
        "**Cómo se usa:** cada sesión que cambia algo del flujo (transcribir, cortar, renderizar, verificar, subir) suma o "
        "actualiza una entrada en `improvements.json`: qué cambió, por qué, cómo se comprobó y en qué commit quedó. Lo "
        "que se descubre y no se arregla en el momento entra como pendiente, con la medición o la reproducción que lo "
        "muestra. Después: `python audit/improvements.py`.",
        "",
        f"## {STATUSES['done']} ({len(done)})",
        "",
        "| Fecha | Commit | Id | Qué | Cómo se comprobó |",
        "|---|---|---|---|---|",
    ]
    for item in done:
        commit = f"`{item['commit']}`" if item.get("commit") else f"*{NO_COMMIT_YET}*"
        lines.append(f"| {item['date']} | {commit} | {item['id']} | **{_cell(item['title'])}.** {_cell(item['evidence'])} "
                     f"| {_cell(item['verified_by'])} |")
    for status in ("in_progress", "pending"):
        group = by_status[status]
        lines += ["", f"## {STATUSES[status]} ({len(group)})"]
        for area, area_label in AREAS.items():
            area_items = sorted((item for item in group if item["area"] == area), key=_impact_order)
            if not area_items:
                continue
            lines += ["", f"### {area_label}", ""]
            for item in area_items:
                details = [f"Impacto {IMPACTS[item['impact']]}.", item["evidence"]]
                if item.get("next_step"):
                    details.append(f"*Próximo paso:* {item['next_step']}")
                if item.get("depends_on"):
                    details.append(f"*Depende de:* {', '.join(item['depends_on'])}.")
                details.append(f"*Origen:* {item['source']}.")
                lines.append(f"- **{item['id']}. {item['title']}.** " + " ".join(details))
    discarded = by_status["discarded"]
    if discarded:
        lines += ["", f"## {STATUSES['discarded']} ({len(discarded)})", ""]
        lines += [f"- **{item['id']}. {item['title']}.** {item['evidence']}" for item in sorted(discarded, key=_impact_order)]
    renamed = registry.get("renamed_paths", [])
    if renamed:
        lines += ["", "## Equivalencias de nombres (26/11/2026)", "",
                  "Los archivos y carpetas del repo pasaron a inglés y a minúsculas. El informe de la auditoría y sus "
                  "reproducciones citan los nombres de antes, que son los del commit auditado.", "",
                  "| Antes | Ahora |", "|---|---|"]
        lines += [f"| `{_cell(old)}` | `{_cell(new)}` |" for old, new in renamed]
    return "\n".join(lines) + "\n"


def summary(registry):
    counts = Counter(item["status"] for item in registry["items"])
    without_commit = sum(1 for item in registry["items"] if item["status"] == "done" and not item.get("commit"))
    return (f"{counts.get('done', 0)} hechas ({without_commit} {NO_COMMIT_YET}), {counts.get('in_progress', 0)} en curso, "
            f"{counts.get('pending', 0)} pendientes")


def build_parser():
    parser = argparse.ArgumentParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog="códigos de salida:\n  0  registro válido (y, con --check, el Markdown al día)\n"
                                            "  1  el JSON tiene errores o, con --check, el Markdown no está al día\n"
                                            "  2  uso incorrecto")
    parser.add_argument("--check", action="store_true", help="no escribe: sale con 1 si hay errores o el Markdown quedó viejo")
    parser.add_argument("--registro", default=DEFAULT_REGISTRY, metavar="JSON", help="el registro (por defecto audit/improvements.json)")
    parser.add_argument("--markdown", default=DEFAULT_MARKDOWN, metavar="MD", help="el Markdown (por defecto audit/IMPROVEMENTS.md)")
    parser.add_argument("--version", action="version", version=f"{PROGRAM} {TOOL_VERSION}")
    return parser


def main(arguments=None):
    try:
        options = build_parser().parse_args(arguments)
    except SystemExit as exit_request:
        return EXIT_USAGE if exit_request.code not in (0, None) else EXIT_OK
    try:
        registry = load_registry(options.registro)
    except (OSError, ValueError) as error:
        sys.stderr.write(f"✘ No pude leer el registro: {error}\n")
        return EXIT_PROBLEMS
    problems = validate(registry, os.path.dirname(os.path.dirname(os.path.abspath(options.registro))))
    if problems:
        sys.stderr.write(f"✘ El registro tiene {len(problems)} problema(s):\n" + "".join(f"  · {problem}\n" for problem in problems))
        return EXIT_PROBLEMS
    markdown = render(registry)
    current = io.open(options.markdown, encoding="utf-8").read() if os.path.exists(options.markdown) else None
    name = os.path.relpath(options.markdown, REPO_FOLDER)
    if options.check:
        if current != markdown:
            sys.stderr.write(f"✘ {name} no está al día con el registro: corré python audit/{PROGRAM}\n")
            return EXIT_PROBLEMS
        print(f"✔ Registro válido y {name} al día: {summary(registry)}")
        return EXIT_OK
    if current != markdown:
        with io.open(options.markdown + TEMPORARY_SUFFIX, "w", encoding="utf-8", newline="\n") as output_file:
            output_file.write(markdown)
        os.replace(options.markdown + TEMPORARY_SUFFIX, options.markdown)
    print(f"✔ {name} {'actualizado' if current != markdown else 'ya estaba al día'}: {summary(registry)}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
