"""An exact quote can still prove nothing. A reader says what they conclude from it before hearing the author's reasons."""
from .evidence import explained
from .timeline import OPENING, clean

SUPPORTS, INSUFFICIENT, UNCLEAR = "supports", "insufficient", "unclear"


def _anchor(point, number=None):
    """Where it is and what it says. Each opening keeps its own place."""
    at = f"G{number}" if point.get("at") == OPENING and number else point.get("at")
    return at, point.get("field", "text"), clean(point.get("quote"))


def _listed(value):
    return [entry for entry in value if isinstance(entry, dict)] if isinstance(value, list) else []


def evidence_points(review):
    """Every passage offered as proof, once, with the promises that rest on it and without the author's conclusion."""
    points = {}

    def add(proof, number, promise):
        if not isinstance(proof, dict) or not clean(proof.get("quote")):
            return
        at, field, quote = key = _anchor(proof, number)
        linked = {name: proof[name]["quote"] for name in ("condition", "show")
                  if isinstance(proof.get(name), dict) and clean(proof[name].get("quote"))}
        point = points.setdefault(key, {
            "at": at, "field": field, "quote": proof["quote"], "origin": proof.get("origin"), "promises": [], "openings": [],
            **linked, **({"source": proof["source"]} if "source" in proof else {})})
        if promise and promise not in point["promises"]:
            point["promises"].append(promise)
        if number and f"G{number}" not in point["openings"]:
            point["openings"].append(f"G{number}")

    proofs = review.get("proofs") if isinstance(review.get("proofs"), dict) else {}
    for number, item in enumerate(review["openings"] if isinstance(review.get("openings"), list) else [], 1):
        if not isinstance(item, dict):
            continue
        for link in [item, *_listed(item.get("next"))]:
            if isinstance(link.get("answer"), str):
                add(proofs.get(link["answer"]), number, link.get("promise"))
        for claim in _listed(item.get("claims")):
            add(claim, number, None)
    for claim in _listed(review.get("claims")):
        add(claim, None, None)
    return points


def check_contrast(critique, review, readers, reject):
    """Return the passages that do not hold their promise and the ones nobody can settle yet."""
    points = evidence_points(review)
    entries = {}
    sent = critique.get("contrast")
    if isinstance(sent, list) and len(_listed(sent)) < len(sent):
        reject("contrast", "Cada contraste es un objeto con at, quote, by, concludes y verdict. Hay uno con otra forma.")
    for entry in _listed(critique.get("contrast")):
        key = _anchor(entry)
        if key in entries:
            reject("contrast", f"{entry.get('at')} «{entry.get('quote')}» tiene dos contrastes. Si no coinciden, dejá el más "
                               "exigente y contá el desacuerdo en missing.")
        entries.setdefault(key, entry)
    if entries.keys() - points.keys():
        reject("contrast", "Hay un contraste de una prueba que ya no se usa. Prepará la lista con read_script.py evidence.")
    reasons = {clean(text) for proof in [*_listed(list((review.get("proofs") or {}).values())), *_listed(review.get("claims"))]
               for text in [proof.get("scope")]}
    reasons |= {clean(item.get("reason")) for item in _listed(review.get("openings"))}
    insufficient, unclear = [], []
    for key, point in points.items():
        entry = entries.get(key)
        where = f"{point['at']} «{point['quote']}»"
        if entry is None:
            reject("contrast", f"Falta decir qué se concluye de {where} sin la explicación de quien escribió.")
        elif clean(entry.get("by")) not in readers:
            reject("contrast", f"Indicá en by quién contrastó {where}. Tiene que haber leído el guion sin escribirlo.")
        elif not explained(entry.get("concludes")):
            reject("contrast", f"Contá en concludes qué demuestra por sí solo {where}.")
        elif clean(entry["concludes"]) in reasons:
            reject("contrast", f"Lo que se concluye de {where} es la explicación de quien escribió. Decilo con lo que viste.")
        elif entry.get("verdict") not in (SUPPORTS, INSUFFICIENT, UNCLEAR):
            reject("contrast", f"Para {where} elegí supports si alcanza, insufficient si no o unclear si hay una duda.")
        elif entry["verdict"] != SUPPORTS and not explained(entry.get("missing")):
            reject("contrast", f"En missing indicá qué dato le falta a {where} o cómo acotar lo que se afirma.")
        elif entry["verdict"] != SUPPORTS and not explained(entry.get("effect")):
            reject("contrast", f"Indicá en effect qué se podría concluir mal o qué decisión queda abierta en {where}.")
        elif entry["verdict"] == SUPPORTS and entry.get("missing"):
            reject("contrast", f"En {where} elegiste supports y completaste missing. Si alcanza, dejalo vacío. Si falta algo, "
                               "cambiá la respuesta.")
        elif entry["verdict"] != SUPPORTS:
            affected = f" Afecta a {', '.join(point['openings'])}." if point["openings"] else ""
            (insufficient if entry["verdict"] == INSUFFICIENT else unclear).append(f"{where}. {entry['missing']}{affected}")
    return insufficient, unclear
