"""Literales mágicos, contratos duplicados y costo del plan de un reel, medidos con el AST del commit auditado.

  1. Números con significado escritos en el cuerpo de las funciones (sin nombre), por módulo.
  2. Contratos que cruzan de un módulo a otro escritos dos veces (sufijos de archivos, claves del manifiesto, rutas del
     kit, colores, volumen objetivo).
  3. Cuánto se escribe a mano en 3 Editados/EXEN6302/reel_plan.py: líneas, números, coordenadas y referencias por índice.

Criterio de «trivial» (no cuenta): 0, 1, -1 y 2 (mitades y dobles), como dice la regla de literales del CLAUDE.md global.
Uso, desde la raíz del repo:  ~/editar-con-ia/python/Scripts/python.exe audit/repro/literals.py
"""
import ast
import re
import sys
from collections import Counter, defaultdict

import common

TRIVIAL_NUMBERS = {0, 1, -1, 2, 0.0, 1.0, -1.0, 2.0}
EXAMPLES_PER_MODULE = 3
PLAN_PATH = common.FROZEN_PLAN   # el plan v5 (el que renderizó reel_v5.mp4), congelado en datos/
INDEXED_HELPERS = ("word", "yellow", "start")
CONTRACTS = (
    ("sufijo del manifiesto de cortes", r'"\.cortes\.json"'),
    ("claves del manifiesto (fuente / transcripcion_fuente)", r'"transcripcion_fuente"'),
    ("sufijo de la transcripción del reel", r'"\.words\.json"'),
    ("carpeta bin del kit (ffmpeg/ffprobe)", r'editar-con-ia/bin|KIT_FOLDER, "bin"'),
    ("gris de fondo de interfaz (236, 238, 241)", r"\(236, 238, 241\)"),
    ("volumen objetivo -14 LUFS", r"I=-14|TARGET_LOUDNESS_LUFS = -14"),
    ("tamaño del reel 1080×1920", r"\(1080, 1920\)|CANVAS_WIDTH = 1080"),
    ("tracking de la etiqueta de carpeta -0.04", r"-\s?0\.04"),
)


def _numbers_in_bodies(tree):
    """Números en el cuerpo de funciones y métodos (no en constantes de módulo ni en valores por defecto)."""
    found = []
    for function in [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        defaults = {id(default) for default in function.args.defaults + function.args.kw_defaults if default is not None}
        for statement in function.body:
            for node in ast.walk(statement):
                if id(node) in defaults:
                    continue
                if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
                    continue
                if isinstance(node, ast.Constant) and type(node.value) in (int, float) and node.value not in TRIVIAL_NUMBERS:
                    found.append((node.lineno, node.value, function.name))
    return found


def magic_section():
    common.section(1, 3, "Números sin nombre dentro de las funciones (por módulo, sin tests)")
    sources = sorted(list(common.ENGINE_FOLDER.glob("*.py")) + list(common.VERIFICATION_FOLDER.glob("*.py")))
    total = 0
    rows = []
    for path in sources:
        text = path.read_text(encoding="utf-8")
        numbers = _numbers_in_bodies(ast.parse(text))
        named = len(re.findall(r"^[A-Z][A-Z0-9_]+ = ", text, flags=re.MULTILINE))
        total += len(numbers)
        rows.append((len(numbers), path, named, numbers))
    for count, path, named, numbers in sorted(rows, key=lambda row: -row[0]):
        by_function = Counter(function for _, _, function in numbers).most_common(EXAMPLES_PER_MODULE)
        hot = ", ".join(f"{function} ({amount})" for function, amount in by_function)
        print(f"  {path.parent.name}/{path.name:<22} {count:4d} sin nombre · {named:3d} constantes con nombre · más en: {hot}")
    print(f"  total: {total} números sin nombre en el cuerpo de funciones")


def contracts_section():
    common.section(2, 3, "Contratos que cruzan módulos, escritos en más de un lugar")
    sources = sorted(list(common.ENGINE_FOLDER.glob("*.py")) + list(common.VERIFICATION_FOLDER.glob("*.py")))
    for label, pattern in CONTRACTS:
        places = []
        for path in sources:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                if re.search(pattern, line):
                    places.append(f"{path.parent.name}/{path.name}:{number}")
        print(f"  {label}: {len(places)} lugar(es) → {', '.join(places) or '—'}")


def plan_section():
    common.section(3, 3, "Costo de armar el plan de un reel (reel_plan.py de EXEN6302)")
    text = PLAN_PATH.read_text(encoding="utf-8")
    tree = ast.parse(text)
    lines = text.splitlines()
    code_lines = [line for line in lines if line.strip() and not line.strip().startswith("#")]
    numbers = [node for node in ast.walk(tree) if isinstance(node, ast.Constant) and type(node.value) in (int, float)
               and node.value not in TRIVIAL_NUMBERS]
    coordinates = [node for node in ast.walk(tree) if isinstance(node, ast.Tuple) and len(node.elts) == 2
                   and all(isinstance(element, ast.Constant) and type(element.value) in (int, float) for element in element_list(node))]
    indexed = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
               and node.func.id in INDEXED_HELPERS and node.args and isinstance(node.args[0], ast.Constant)]
    times = sorted({node.value for node in numbers if isinstance(node.value, float) and node.value >= 3.0})
    calls = Counter(node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name))
    print(f"  {len(lines)} líneas ({len(code_lines)} con código)")
    print(f"  {len(numbers)} números escritos a mano · {len(coordinates)} pares (x, y) · {len(times)} tiempos absolutos distintos en segundos")
    print(f"  {len(indexed)} referencias a palabras por número de posición (word/yellow/start)")
    print(f"  piezas: {calls['WordBlock']} WordBlock, {calls['Framing']} Framing, {calls['TitleLine']} TitleLine, "
          f"{calls['MapCard']} MapCard, {calls['SoundEvent']} SoundEvent, {calls['LightLeak']} LightLeak")


def element_list(node):
    return node.elts


def main():
    common.banner("Literales, contratos duplicados y costo del plan")
    magic_section()
    contracts_section()
    plan_section()
    return 0


if __name__ == "__main__":
    sys.exit(main())
