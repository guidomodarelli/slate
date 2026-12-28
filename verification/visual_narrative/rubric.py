"""Reviewers justify each score. Compute editorial limits without inferring audience performance."""
from decimal import Decimal

from thresholds import HOOK_SECONDS
from .plan import clean, number, require

WEIGHTS = {
    "autonomy": 25,
    "low_load": 15,
    "hook": 15,
    "story": 15,
    "curiosity": 10,
    "transformation": 10,
    "continuity": 5,
    "complementarity": 5,
}
MINIMUM_OVERALL = Decimal("8.5")
MINIMUM_COMPONENT = {"autonomy": 8, "low_load": 8, "hook": 8}
MAX_ROUNDS = 3
MAXIMUM_SCORE = 10

REMEDIES = {
    "autonomy": ("dirección", "Mostrá quién inicia el gesto y quién recibe su consecuencia."),
    "low_load": ("edición", "Separá la lectura de la acción y quitá un foco competidor."),
    "hook": ("dirección", "Probá el primer gesto aislado y conectalo con su recompensa."),
    "story": ("guion visual", "Enlazá la causa con la intervención en una misma acción."),
    "curiosity": ("guion visual", "Revelá una consecuencia o eliminá el relleno."),
    "transformation": ("dirección de arte", "Dejá reconocible el mismo elemento antes y después."),
    "continuity": ("edición", "Revisá la dirección del gesto, el objeto y su posición al cortar."),
    "complementarity": ("edición", "Separá el aporte de la imagen, la voz, el sonido y el texto."),
}


class ScoreDeficit(ValueError):
    """Route a deficient dimension without inventing a reviewer's finding."""

    def __init__(self, key, detail):
        super().__init__(detail)
        self.key = key


def timed(entry, duration, where):
    time = entry.get("at") if isinstance(entry, dict) else None
    if not number(time) or not 0 <= time < duration:
        raise ValueError(f"{where} · ubicá la evidencia entre 0 y {duration:g} s")
    return time


def grade(ratings, duration):
    """Apply component floors before comparing the exact weighted score."""
    if not isinstance(ratings, dict) or set(ratings) != set(WEIGHTS):
        raise ValueError(f"justificá la rúbrica completa ({', '.join(WEIGHTS)})")
    total = Decimal(0)
    seen = set()
    for key, weight in WEIGHTS.items():
        item = ratings[key]
        require(item, ("evidence",), key)
        timed(item, min(HOOK_SECONDS, duration) if key == "hook" else duration, key)
        evidence = clean(item["evidence"])
        if evidence in seen:
            raise ValueError(f"{key} · aportá una observación propia del criterio")
        seen.add(evidence)
        score = item.get("score")
        if not number(score) or not 1 <= score <= MAXIMUM_SCORE:
            raise ValueError(f"{key} · usá una nota de 1 a {MAXIMUM_SCORE}")
        minimum = MINIMUM_COMPONENT.get(key)
        if minimum and score < minimum:
            raise ScoreDeficit(key, f"{key} obtuvo {score:g}, por debajo de {minimum}. {item['evidence']}")
        total += Decimal(str(score)) * weight
    total /= 100
    if total < MINIMUM_OVERALL:
        key = max(WEIGHTS, key=lambda item: WEIGHTS[item] * (MAXIMUM_SCORE - ratings[item]["score"]))
        raise ScoreDeficit(key, f"la narrativa visual obtuvo {total} sobre 10, por debajo de {MINIMUM_OVERALL}")
    return total


def corrections(report, scenes):
    """Route actionable findings to their owners and block unresolved critical failures."""
    attempt = report.get("round")
    if type(attempt) is not int or not 1 <= attempt <= MAX_ROUNDS:
        raise ValueError(f"registrá una ronda entre 1 y {MAX_ROUNDS}. Informá los pendientes al agotar el límite")
    findings = report.get("findings")
    if not isinstance(findings, list):
        raise ValueError("faltan los hallazgos de la revisión")
    pending = []
    for finding in findings:
        require(finding, ("scene", "problem", "impact", "cause", "fix", "owner"), "hallazgo")
        slug = finding["scene"]
        if slug not in scenes:
            raise ValueError(f"{slug} · vinculá el hallazgo a una escena del montaje")
        scene = scenes[slug]
        if timed(finding, scene["until"], slug) < scene["at"]:
            raise ValueError(f"{slug} · ubicá el hallazgo dentro de su escena")
        if finding.get("severity") not in ("critica", "correccion", "sugerencia"):
            raise ValueError(f"{slug} · indicá si bloquea la comprensión o es una sugerencia")
        if finding.get("status") == "corregido":
            require(finding, ("result", "regression"), slug + " · repetí la revisión de la corrección")
        elif finding.get("status") == "conservar" and finding["severity"] == "sugerencia":
            require(finding, ("reason",), slug)
        else:
            pending.append(finding)
    return pending
