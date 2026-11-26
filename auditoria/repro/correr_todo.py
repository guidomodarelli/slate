"""Corre todas las reproducciones de la auditoría, una por una, y guarda cada salida en auditoria/salidas/<nombre>.txt.

Uso, desde la raíz del repo (tarda unos 7 minutos; --rapido saltea mutaciones, prototipos y perfil):
  ~/editar-con-ia/python/Scripts/python.exe auditoria/repro/correr_todo.py [--rapido]

Las dos suites se corren dos veces: sobre el commit auditado (copia exportada, ver comun.py) y sobre el árbol de trabajo.
Nada escribe en «2 Crudos», «3 Editados», Estilos/ ni Verificacion/.
"""
import os
import subprocess
import sys
import time

import comun
from informe import Reporter

REPRO_FOLDER = comun.REPO / "auditoria" / "repro"
OUTPUT_FOLDER = comun.REPO / "auditoria" / "salidas"
SUITES = ("Estilos/estilo_kinetico/tests/test_estilo_kinetico.py", "Verificacion/tests/test_verificacion.py")
QUICK_STEPS = ("hook_casos.py", "calibracion.py", "supuestos.py", "portabilidad.py", "claude_md.py", "errores_silenciosos.py",
               "literales.py")
SLOW_STEPS = ("mutaciones.py", "prototipos_rendimiento.py", "perfil_render.py cuadros 1.0 8.4 14.5 22.5 29.5")
STEP_TIMEOUT_SECONDS = 1200


def _run(command, output_name, cwd):
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1"}
    begin = time.monotonic()
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            env=environment, timeout=STEP_TIMEOUT_SECONDS)
    (OUTPUT_FOLDER / f"{output_name}.txt").write_text(result.stdout + result.stderr, encoding="utf-8")
    return result.returncode, time.monotonic() - begin


def main(arguments):
    steps = [(f"suite {suite.split('/')[-1]} ({where})", [sys.executable, str(root / suite)], f"suite_{where}_{index}", root)
             for where, root in (("commit", comun.SNAPSHOT), ("arbol", comun.REPO)) for index, suite in enumerate(SUITES, start=1)]
    chosen = QUICK_STEPS if "--rapido" in arguments else QUICK_STEPS + SLOW_STEPS
    for step in chosen:
        script, *step_arguments = step.split()
        steps.append((step, [sys.executable, str(REPRO_FOLDER / script), *step_arguments], script.replace(".py", ""), comun.REPO))
    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    reporter = Reporter(sys.stdout, len(steps))
    reporter.banner(f"Auditoría de slate: todas las reproducciones · commit {comun.AUDITED_COMMIT}")
    outcomes = []
    try:
        for label, command, output_name, cwd in steps:
            reporter.step(label)
            exit_code, seconds = _run(command, output_name, cwd)
            outcomes.append((label, exit_code, seconds, output_name))
    finally:
        reporter.stop()
    lines = [f"{'✔' if exit_code == 0 else '✘'} {label}: código {exit_code}, {seconds:.0f} s → salidas/{name}.txt"
             for label, exit_code, seconds, name in outcomes]
    comun.summary(lines, ok=all(exit_code == 0 for _, exit_code, _, _ in outcomes))
    return 0 if all(exit_code == 0 for _, exit_code, _, _ in outcomes) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
