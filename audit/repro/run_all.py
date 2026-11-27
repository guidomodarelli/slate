"""Corre todas las reproducciones de la auditoría, una por una, y guarda cada salida en audit/outputs/<nombre>.txt.

Uso, desde la raíz del repo (tarda unos 7 minutos; --rapido saltea mutaciones, prototipos y perfil):
  ~/editar-con-ia/python/Scripts/python.exe audit/repro/run_all.py [--rapido]

Las dos suites se corren dos veces: sobre el commit auditado (copia exportada, ver common.py) y sobre el árbol de trabajo.
Nada escribe en «2 Crudos», «3 Editados», Estilos/ ni Verificacion/.
"""
import os
import subprocess
import sys
import time

import common
from informe import Reporter

REPRO_FOLDER = common.REPO / "audit" / "repro"
OUTPUT_FOLDER = common.REPO / "audit" / "outputs"
# Las suites del commit exportado (con sus nombres de entonces) y las del árbol de trabajo (con los nombres de hoy)
SNAPSHOT_SUITES = ("Estilos/estilo_kinetico/tests/test_estilo_kinetico.py", "Verificacion/tests/test_verificacion.py")
WORKING_TREE_SUITES = ("styles/kinetic/tests/test_kinetic_style.py", "verification/tests/test_verification.py",
                       "transcription/tests/test_transcription.py", "cutting/tests/test_cutting.py", "cutting/tests/test_pause_sound.py",
                       "assets/tests/test_export_assets.py",
                       "skill-rules/tests/test_link_skill_rules.py", "kit-check/tests/test_check_kit.py",
                       "githooks/tests/test_pre_commit.py", "audit/tests/test_improvements.py")
QUICK_STEPS = ("hook_cases.py", "calibration.py", "assumptions.py", "portability.py", "claude_md.py", "silent_errors.py",
               "literals.py")
SLOW_STEPS = ("mutations.py", "verifier_mutations.py", "performance_prototypes.py", "render_profile.py cuadros 1.0 8.4 14.5 22.5 29.5")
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
             for where, root, suites in (("commit", common.SNAPSHOT, SNAPSHOT_SUITES), ("arbol", common.REPO, WORKING_TREE_SUITES))
             for index, suite in enumerate(suites, start=1)]
    chosen = QUICK_STEPS if "--rapido" in arguments else QUICK_STEPS + SLOW_STEPS
    for step in chosen:
        script, *step_arguments = step.split()
        steps.append((step, [sys.executable, str(REPRO_FOLDER / script), *step_arguments], script.replace(".py", ""), common.REPO))
    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    reporter = Reporter(sys.stdout, len(steps))
    reporter.banner(f"Auditoría de slate: todas las reproducciones · commit {common.SNAPSHOT_COMMIT}")
    outcomes = []
    try:
        for label, command, output_name, cwd in steps:
            reporter.step(label)
            exit_code, seconds = _run(command, output_name, cwd)
            outcomes.append((label, exit_code, seconds, output_name))
    finally:
        reporter.stop()
    lines = [f"{'✔' if exit_code == 0 else '✘'} {label}: código {exit_code}, {seconds:.0f} s → outputs/{name}.txt"
             for label, exit_code, seconds, name in outcomes]
    common.summary(lines, ok=all(exit_code == 0 for _, exit_code, _, _ in outcomes))
    return 0 if all(exit_code == 0 for _, exit_code, _, _ in outcomes) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
