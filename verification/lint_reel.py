"""Linter editorial: dice qué le falta a un reel kinético para estar terminado (ritmo, zoom, gráficos, sonido…).

Uso:
  python lint_reel.py <reel.mp4> [--json] [--no-video]

Código de salida: 0 si no hay errores (puede haber avisos), 1 si hay errores o no se pudo medir.
Las reglas y cómo arreglarlas: verification/editorial_lint/README.md. Una excepción justificada de una pieza se escribe en
su project.txt: «excepcion: <id de la regla> | <motivo>».
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from editorial_lint import CHECK_NAME, as_check_results, lint_reel  # noqa: E402
from results import ERROR, WARNING  # noqa: E402
from terminal_report import Reporter  # noqa: E402

EXIT_OK = 0
EXIT_PROBLEMS = 1
LINT_STEPS = 1

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def findings_as_json(reel_path, findings):
    """El resultado para una IA: lista de hallazgos con su id, severidad, mensaje y arreglo."""
    return {"reel": reel_path, "ok": not any(finding.severity == ERROR for finding in findings),
            "errors": sum(finding.severity == ERROR for finding in findings),
            "warnings": sum(finding.severity == WARNING for finding in findings),
            "findings": [{"rule": finding.rule_id, "severity": finding.severity, "message": finding.message,
                          "fix": finding.fix, "seconds": [list(span) for span in finding.seconds]}
                         for finding in findings]}


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Linter editorial de un reel kinético.")
    parser.add_argument("reel", help="el video terminado (mp4)")
    parser.add_argument("--json", action="store_true", help="salida en JSON para otra IA")
    parser.add_argument("--no-video", action="store_true", help="no leer el video (no mide pixelados)")
    options = parser.parse_args(arguments)
    if not os.path.exists(options.reel):
        print(f"No pude correr el linter: no existe el archivo «{options.reel}»", file=sys.stderr)
        return EXIT_PROBLEMS
    reporter = Reporter(sys.stdout, LINT_STEPS, force_plain=options.json)
    if not options.json:
        reporter.banner(f"{CHECK_NAME}: {os.path.basename(options.reel)}")
        reporter.step("Midiendo ritmo, cámara, gráficos, texto, sonido y transiciones")
    try:
        findings = lint_reel(options.reel, measure_video=not options.no_video)
    finally:
        reporter.stop()
    if options.json:
        print(json.dumps(findings_as_json(options.reel, findings), ensure_ascii=False, indent=1))
    else:
        results = as_check_results(findings)
        reporter.results(results)
        errors = sum(result.status == ERROR for result in results)
        warnings = sum(result.status == WARNING for result in results)
        if errors:
            reporter.box(f"{errors} error(es) editorial(es): el trabajo no está terminado hasta corregirlos", "error")
        elif warnings:
            reporter.box(f"Sin errores, con {warnings} aviso(s): resolvelos o dejá la excepción escrita", "aviso")
        else:
            reporter.box("Pasa el linter editorial", "ok")
    return EXIT_PROBLEMS if any(finding.severity == ERROR for finding in findings) else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
