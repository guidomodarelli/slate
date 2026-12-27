"""Runs the rules and builds the result: findings, project exceptions and summary."""
from dataclasses import replace

from results import ERROR, INFO, OK, WARNING, CheckResult

from . import rules  # noqa: F401  (registers the rules)
from .constants import MIN_LINT_SECONDS, MISSING_LAYER_RULE
from .context import LintInputError, is_kinetic_project, load_context, project_fields
from .direction import RULE_ID as DIRECTION_RULE
from .measures import absent_layers
from .model import REGISTRY, Finding
from .rules.channels import RULE_ID as CHANNEL_RULE

CHECK_NAME = "Linter editorial"
EXCEPTION_PREFIX = "excepción de la pieza: "


def lint_context(context, *, only=None):
    """All the findings of the rules. A finding whose rule has an exception written in project.txt becomes
    informational and carries the reason. The exception for a missing layer covers the rules that ask for a layer the
    piece does not have."""
    findings = []
    missing_layer_reason = context.exceptions.get(MISSING_LAYER_RULE)
    left_out = absent_layers(context) if missing_layer_reason else set()
    for registered in REGISTRY:
        if (only is not None and registered.id not in only) or not registered.applies_to(context):
            continue
        for finding in registered.check(context):
            reason = (context.exceptions.get(finding.rule_id)
                      or (missing_layer_reason if registered.layer in left_out else None))
            if reason and finding.rule_id != DIRECTION_RULE and finding.severity in (ERROR, WARNING):
                finding = replace(finding, severity=INFO, message=f"{EXCEPTION_PREFIX}{reason}. {finding.message}")
            findings.append(finding)
    return findings


def lint_reel(reel_path, measure_video=True):
    """Findings of the reel (list of Finding). Without a layout: an error if the reel is from the kinetic engine, otherwise informational."""
    try:
        context = load_context(reel_path, measure_video)
    except LintInputError as error:
        fields = project_fields(reel_path)
        severity = ERROR if is_kinetic_project(reel_path, fields) else INFO
        return [Finding("lint.cannot-measure", severity, str(error),
                        "exportá el reel con Kinetic y guardá sus informes .layout.json y .sound.json junto al MP4")]
    if context.duration < MIN_LINT_SECONDS:
        findings = lint_context(context, only={DIRECTION_RULE, CHANNEL_RULE})
        return [*findings, Finding("lint.too-short", INFO, f"el reel dura {context.duration:.1f} s. "
                                  f"Con menos de {MIN_LINT_SECONDS:g} s se omiten los controles de ritmo.", "")]
    return lint_context(context)


def as_check_results(findings):
    """The findings as verifier CheckResults (one per finding; one OK if there are no problems)."""
    problems = [finding for finding in findings if finding.severity in (ERROR, WARNING)]
    results = [CheckResult(CHECK_NAME, finding.severity,
                           f"[{finding.rule_id}] {finding.message}\nCómo arreglarlo: {finding.fix}" if finding.fix
                           else f"[{finding.rule_id}] {finding.message}") for finding in findings]
    if not problems and not any(finding.rule_id.startswith("lint.") for finding in findings):
        results.append(CheckResult(CHECK_NAME, OK, "no encontré avisos ni errores editoriales"))
    return results


def check_editorial_lint(reel_path, measure_video=True):
    """What verify_reel uses: the linter CheckResults."""
    return as_check_results(lint_reel(reel_path, measure_video))
