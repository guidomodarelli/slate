"""Compare several reasons to watch before settling on the openings that get written."""
import re

from .evidence import explained
from .patterns import MOTIVES
from .timeline import clean
from .variety import similar

MECHANISMS = 5
KEPT = re.compile(r"G([1-9]\d*)")


def check_exploration(review, openings, report):
    """Rewording an opening is not exploring. Each mechanism gives a different reason and owes something."""
    tried = review.get("exploration")
    if tried is None:
        report["warnings"].append(
            f"[exploration.missing] Antes de quedarte con {len(openings)}, probá {MECHANISMS} motivos distintos para seguir "
            "mirando y anotalos en «exploration». Si solo corregís una frase puntual, no hace falta.")
        return
    errors = report["errors"]
    entries = tried if isinstance(tried, list) else []
    kept, motives, texts = [], [], []
    for number, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or not all(explained(entry.get(key)) for key in ("says", "question", "owes")):
            errors.append(f"[exploration.entry] En el enfoque {number} anotá qué dice (says), qué pregunta deja abierta "
                          "(question) y qué queda obligado a mostrar (owes).")
            continue
        motive = entry.get("motive")
        if not isinstance(motive, str) or motive not in MOTIVES or motive in motives:
            errors.append(f"[exploration.motive] El enfoque {number} necesita un motivo propio. Elegí entre "
                          f"{', '.join(sorted(MOTIVES))}.")
        motives.append(motive)
        for other, text in texts:
            if similar(entry["says"], text):
                errors.append(f"[exploration.synonyms] Los enfoques {other} y {number} dicen lo mismo con otras palabras.")
        texts.append((number, entry["says"]))
        version = KEPT.fullmatch(entry["kept"]) if isinstance(entry.get("kept"), str) else None
        if version:
            index = int(version[1]) - 1
            if index >= len(openings) or clean(openings[index]["dice"]) != clean(entry["says"]):
                errors.append(f"[exploration.kept] El enfoque {number} no coincide con la apertura {entry['kept']}.")
            kept.append(entry["kept"])
        elif not explained(entry.get("discarded")):
            errors.append(f"[exploration.discarded] Explicá en discarded por qué el enfoque {number} quedó afuera.")
    if len(entries) < MECHANISMS:
        errors.append(f"[exploration.few] Hay {len(entries)} enfoques. Probá al menos {MECHANISMS} antes de elegir.")
    if sorted(kept) != [f"G{number}" for number in range(1, len(openings) + 1)]:
        errors.append("[exploration.kept] Cada apertura final tiene que salir de un enfoque explorado.")
