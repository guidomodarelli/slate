"""Corre las reglas y arma el resultado: hallazgos, excepciones del proyecto y resumen."""
from dataclasses import replace

from results import ERROR, INFO, OK, WARNING, CheckResult

from . import rules  # noqa: F401  (registra las reglas)
from .constants import MIN_LINT_SECONDS
from .context import LintInputError, is_kinetic_project, load_context, project_fields
from .model import REGISTRY, Finding

CHECK_NAME = "Linter editorial"
EXCEPTION_PREFIX = "excepción de la pieza: "


def lint_context(context):
    """Todos los hallazgos de las reglas. Un hallazgo cuya regla tiene una excepción escrita en el project.txt pasa a ser
    informativo y lleva el motivo."""
    findings = []
    for registered in REGISTRY:
        for finding in registered.check(context):
            reason = context.exceptions.get(finding.rule_id)
            if reason and finding.severity in (ERROR, WARNING):
                finding = replace(finding, severity=INFO, message=f"{EXCEPTION_PREFIX}{reason}. {finding.message}")
            findings.append(finding)
    return findings


def lint_reel(reel_path, measure_video=True):
    """Hallazgos del reel (lista de Finding). Sin layout: un error si el reel es del motor kinético, si no, informativo."""
    try:
        context = load_context(reel_path, measure_video)
    except LintInputError as error:
        fields = project_fields(reel_path)
        severity = ERROR if is_kinetic_project(reel_path, fields) else INFO
        return [Finding("lint.cannot-measure", severity, str(error),
                        "renderizá el reel con el motor kinético y dejá su .layout.json al lado del MP4")]
    if context.duration < MIN_LINT_SECONDS:
        return [Finding("lint.too-short", INFO, f"el reel dura {context.duration:.1f} s: menos de {MIN_LINT_SECONDS:g} s "
                        "no tiene ritmo que medir", "")]
    return lint_context(context)


def as_check_results(findings):
    """Los hallazgos como CheckResult del verificador (uno por hallazgo; uno OK si no hay problemas)."""
    problems = [finding for finding in findings if finding.severity in (ERROR, WARNING)]
    results = [CheckResult(CHECK_NAME, finding.severity,
                           f"[{finding.rule_id}] {finding.message}\nCómo arreglarlo: {finding.fix}" if finding.fix
                           else f"[{finding.rule_id}] {finding.message}") for finding in findings]
    if not problems and not any(finding.rule_id.startswith("lint.") for finding in findings):
        results.append(CheckResult(CHECK_NAME, OK, "el reel tiene ritmo, variedad de cámara, gráficos grandes y sonido "
                                                    "con acentos"))
    return results


def check_editorial_lint(reel_path, measure_video=True):
    """Lo que usa verify_reel: los CheckResult del linter."""
    return as_check_results(lint_reel(reel_path, measure_video))
