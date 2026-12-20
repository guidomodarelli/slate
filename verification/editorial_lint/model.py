"""Editorial linter types: what each rule measures, what it finds and the rule registry."""
from dataclasses import dataclass, field

from results import ERROR, INFO, WARNING  # noqa: F401  (re-exported for the rules)

RULE_ID_SEPARATOR = "."


@dataclass(frozen=True)
class Finding:
    """A rule problem: what is missing, in which seconds and how to fix it with the engine."""
    rule_id: str
    severity: str
    message: str
    fix: str
    seconds: tuple = ()        # ((from, to), ...) of what was measured, to display it


@dataclass
class LintContext:
    """Everything the rules measure, read once. A datum that could not be read is None: the rule that needs it
    says it could not measure instead of passing."""
    duration: float
    fps: float
    size: tuple
    elements: tuple                      # layout_checks.Element
    sound: dict = None                   # <reel>.sound.json
    pixelate_times: list = None          # seconds with a pixelate measured in the video, or None if not measured
    exceptions: dict = field(default_factory=dict)   # rule id -> reason, from project.txt
    kept_breaths: list = None            # [(video start, video end, raw name)] measured in the raw files, or None
    continuity: list = field(default_factory=list)   # (join time, warning) or None without clean audio
    narrative: list = field(default_factory=list)

    def of_kind(self, kind):
        return [element for element in self.elements if element.kind == kind]


@dataclass(frozen=True)
class Rule:
    id: str
    summary: str
    check: callable


REGISTRY = []


def rule(rule_id, summary):
    """Registers the rule: the function receives a LintContext and returns a list of Finding."""
    def register(function):
        if RULE_ID_SEPARATOR not in rule_id or any(existing.id == rule_id for existing in REGISTRY):
            raise ValueError(f"editorial_lint.model.rule: id inválido o repetido «{rule_id}»")
        REGISTRY.append(Rule(rule_id, summary, function))
        return function
    return register


def span_text(spans, limit=4):
    """Formats "2.0-4.5 s, 9.0-12.0 s" to list the stretches of a finding."""
    shown = ", ".join(f"{start:.1f}–{end:.1f} s" for start, end in spans[:limit])
    return shown + (f" y {len(spans) - limit} más" if len(spans) > limit else "")
