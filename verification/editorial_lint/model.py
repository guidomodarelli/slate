"""Tipos del linter editorial: lo que mide cada regla, lo que encuentra y el registro de reglas."""
from dataclasses import dataclass, field

from results import ERROR, INFO, WARNING  # noqa: F401  (se re-exportan para las reglas)

RULE_ID_SEPARATOR = "."


@dataclass(frozen=True)
class Finding:
    """Un problema de una regla: qué falta, en qué segundos y cómo se arregla con el motor."""
    rule_id: str
    severity: str
    message: str
    fix: str
    seconds: tuple = ()        # ((desde, hasta), …) de lo que se midió, para mostrarlo


@dataclass
class LintContext:
    """Todo lo que miden las reglas, leído una sola vez. Un dato que no se pudo leer es None: la regla que lo necesita
    dice que no pudo medir en vez de aprobar."""
    duration: float
    fps: float
    size: tuple
    elements: tuple                      # layout_checks.Element
    sound: dict = None                   # <reel>.sound.json
    pixelate_times: list = None          # segundos con pixelado medido en el video, o None si no se midió
    exceptions: dict = field(default_factory=dict)   # id de regla → motivo, de project.txt

    def of_kind(self, kind):
        return [element for element in self.elements if element.kind == kind]


@dataclass(frozen=True)
class Rule:
    id: str
    summary: str
    check: callable


REGISTRY = []


def rule(rule_id, summary):
    """Registra la regla: la función recibe un LintContext y devuelve una lista de Finding."""
    def register(function):
        if RULE_ID_SEPARATOR not in rule_id or any(existing.id == rule_id for existing in REGISTRY):
            raise ValueError(f"editorial_lint.model.rule: id inválido o repetido «{rule_id}»")
        REGISTRY.append(Rule(rule_id, summary, function))
        return function
    return register


def span_text(spans, limit=4):
    """«2.0–4.5 s, 9.0–12.0 s» para listar los tramos de un hallazgo."""
    shown = ", ".join(f"{start:.1f}–{end:.1f} s" for start, end in spans[:limit])
    return shown + (f" y {len(spans) - limit} más" if len(spans) > limit else "")
