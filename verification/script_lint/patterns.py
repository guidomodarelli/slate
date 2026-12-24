"""Reconcile the selection with the families of skill-rules/estudios/hook-patterns.md."""
import re

from .evidence import explained
from .timeline import clean

# Stable guide numbers. A variation is another rendering of its parent, not a new family.
FAMILIES = {
    1: "advertencia", 2: "posibilidad o costo", 3: "error aparente", 4: "de A a B",
    5: "experiencia propia", 6: "prueba realizada", 7: "transformación personal",
    8: "contra la corriente", 9: "lista", 10: "objeción", 11: "contraste",
}
VARIANTS = {"sin-culpa": 8, "costo": 2, "no-salio": 5, "preguntas": 9, "dia": 7}
ORIGINAL = "propio"
MOTIVES = {
    "accion", "contraste", "decision", "identificacion", "misterio", "objecion",
    "resultado", "reto", "riesgo", "relato", "sorpresa",
}
CARDINALS = (
    "cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez",
    "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve", "veinte",
)


def _family(value):
    return type(value) is int and value in FAMILIES


def selection(item, label, report):
    """Return public identifiers only. The trigger and answer are anchored by the script review."""
    pattern = item.get("pattern")
    errors = report["errors"]
    if not isinstance(pattern, dict):
        errors.append(f"[{label} pattern.missing] Elegí un patrón de la guía o explicá la apertura propia.")
        return None
    family, motive = pattern.get("id"), pattern.get("motive")
    if not _family(family) and family != ORIGINAL:
        errors.append(f"[{label} pattern.id] Usá el número del catálogo de ganchos o «propio».")
        return None
    result = {"label": label, "id": family, "motive": motive}
    if "variant" in pattern:
        variant = pattern["variant"]
        if not isinstance(variant, str) or VARIANTS.get(variant) != family:
            errors.append(f"[{label} pattern.variant] La variante debe pertenecer al patrón elegido.")
        else:
            result["variant"] = variant
    if not isinstance(motive, str) or motive not in MOTIVES:
        errors.append(f"[{label} pattern.motive] Indicá qué invita a seguir mirando. Elegí entre {', '.join(sorted(MOTIVES))}.")
        return None
    if not explained(pattern.get("fit")):
        errors.append(f"[{label} pattern.fit] Explicá cómo funciona la frase con la prueba de esta pieza.")
    report["patterns"].append(result)
    return result


def check_catalog(review, report):
    """Account for each family once, either on an opening or in a justified group of exclusions."""
    covered = {choice["id"] for choice in report["patterns"] if choice["id"] != ORIGINAL}
    groups = review.get("discardedPatterns", [])
    errors = report["errors"]
    if not isinstance(groups, list):
        errors.append("[catalog.invalid] Agrupá los patrones descartados por motivo en «discardedPatterns».")
        return
    for number, group in enumerate(groups, 1):
        ids = group.get("ids") if isinstance(group, dict) else None
        if (not isinstance(ids, list) or not ids or not all(_family(value) for value in ids)
                or not explained(group.get("reason"))):
            errors.append(f"[catalog.invalid] Revisá los números y el motivo concreto del descarte {number}.")
            continue
        for family in ids:
            if family in covered:
                errors.append(f"[catalog.conflict] El patrón {family} ya se eligió o se descartó antes.")
            covered.add(family)
    missing = FAMILIES.keys() - covered
    if missing:
        pending = ", ".join(f"{family} ({FAMILIES[family]})" for family in sorted(missing))
        errors.append(f"[catalog.missing] Falta elegir o explicar el descarte de {pending}. Revisá hook-patterns.md.")


def _list_matches(timeline, item):
    """Count different located items, not the number of entries in an unchecked list."""
    items = item["pattern"].get("items")
    if not isinstance(items, list) or not items:
        return False
    count = len(items)
    numbers = {str(count)}
    if count < len(CARDINALS):
        numbers.add(CARDINALS[count])
    if count == 1:
        numbers.update(("un", "una"))
    # Ask for the exact part that counts items, not e.g. the two photos in «dos fotos con tres datos».
    tokens = re.findall(r"\w+(?:[.,:]\d+)*", clean(item.get("trigger")))
    counts = [token for token in tokens if token[0].isdigit() or token in CARDINALS or token in ("un", "una")]
    if len(counts) != 1 or counts[0] not in numbers:
        return False
    if not all(isinstance(anchor, dict) for anchor in items):
        return False
    quotes = [clean(anchor.get("quote")) for anchor in items]
    if not all(quotes) or len(set(quotes)) != count:
        return False
    # Reserve specific phrases first so «la hora» can match again after «la hora de entrada».
    points = []
    for anchor in sorted(items, key=lambda entry: len(clean(entry["quote"])), reverse=True):
        point = timeline.locate_result(anchor, excluding=points)
        if not point:
            return False
        points.append(point)
    return True


def check_support(timeline, item, choice, proof, reject):
    """Apply objective evidence requirements. The author still verifies the meaning of every example."""
    if choice is None:
        return
    family, variant = choice["id"], choice.get("variant")
    if family == 9 and not _list_matches(timeline, item):
        reject("pattern.items", "Citá una sola cantidad en «trigger». Usá una cita distinta por elemento en «pattern.items». Si se repite una frase, agregá contexto para que las citas no se superpongan.")
    if (family in (5, 7) and proof.get("origin") != "documented"
            and not (variant == "no-salio" and proof.get("origin") == "example")):
        reject("pattern.experience", "La experiencia personal necesita un hecho documentado. Revisá el origen o cambiá el enfoque.")
    if family == 6 and proof.get("origin") not in ("documented", "demo"):
        reject("pattern.experience", "Para contar una prueba propia, identificá el material o mostrá la demostración.")
