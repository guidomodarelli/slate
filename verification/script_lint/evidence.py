"""Check declarations against the locally available text, without claiming to verify a source."""
import re
from urllib.parse import urlsplit

from .quantities import amounts, hours_between, hours_outside
from .timeline import OPENING, clean, match_quote

KINDS = {"cause", "comparison", "method", "outcome", "story", "opinion"}
ORIGINS = {"documented", "example", "demo", "opinion"}
EXAMPLE = re.compile(r"\b(ejemplos?|simulad[ao]s?|simulación|fictici[oa]s?|hipotétic[ao]s?|supongamos|imaginá)\b")


def meaningful(value):
    """Reject checklist placeholders without setting a minimum length for the script."""
    text = clean(value).strip(" .!?…-")
    return any(letter.isalpha() for letter in text) and text not in {
        "ok", "sí", "si", "aprobado", "revisado", "pendiente", "n/a", "true", "false",
        "por definir", "sin definir", "por completar", "a completar", "a confirmar", "no aplica",
    }


def explained(value):
    """A choice or exception needs a reason, beyond a label or a stock approval."""
    words = re.findall(r"\w+", clean(value))
    return meaningful(value) and len(set(words)) > 1 and " ".join(words) not in {
        "más viral", "mas viral", "es viral", "no corresponde", "sin motivo", "todo bien",
    }


def valid_reference(source):
    if not isinstance(source, str):
        return False
    if source.startswith("material:"):
        return meaningful(source.removeprefix("material:"))
    try:
        url = urlsplit(source)
    except ValueError:
        return False
    return url.scheme in ("https", "http") and bool(url.hostname) and not url.username and not url.password


def check_origin(timeline, proof, answer, shape, reject):
    """A label must precede the claim. Text and a demonstration are different evidence."""
    origin = proof.get("origin")
    if not isinstance(origin, str) or origin not in ORIGINS:
        reject("proof.origin", "Distinguí material documentado, ejemplo, demostración y opinión.")
        return
    if not meaningful(proof.get("scope")):
        reject("proof.scope", "Explicá qué permite concluir la prueba y qué queda sin demostrar.")
    if shape in ("caso", "error_propio") and origin != "documented":
        reject("proof.case", "Un caso real requiere respaldo. Cambiá el formato si es una recreación.")
    if origin == "documented" and not valid_reference(proof.get("source")):
        reject("proof.source", "Indicá una fuente concreta o el material autorizado y su ubicación.")
    if origin == "opinion" and (proof.get("kind") != "opinion" or amounts(answer.quote)):
        reject("proof.opinion", "Una opinión solo respalda una opinión, no un hecho.")
    if origin == "demo":
        show = proof.get("show")
        shown = timeline.locate_result(show)
        if not shown or show.get("field") != "shot":
            reject("proof.show", "Señalá en las tomas la acción que demuestra el resultado.")
    if origin == "example" or amounts(answer.quote) or "condition" in proof:
        condition = timeline.locate_result(proof.get("condition"))
        if not condition or (condition.section != answer.section and condition.start >= answer.end):
            reject("proof.condition", "Marcá el alcance, la condición o el ejemplo donde se afirma el dato o antes.")
        elif origin == "example" and not EXAMPLE.search(condition.quote):
            reject("proof.example", "Identificá el ejemplo en la voz, la placa o la toma, no solo en la revisión.")


def resolve(timeline, proofs, item, script, reject):
    """A cause and a comparison can concern the same thing without answering the same question."""
    identifier = item.get("answer")
    proof = proofs.get(identifier) if isinstance(identifier, str) else None
    if not isinstance(proof, dict):
        reject("proof.missing", "Vinculá la promesa con una prueba concreta.")
        return None
    expects = item.get("expects")
    if not isinstance(expects, str) or expects not in KINDS or expects != proof.get("kind"):
        reject("promise.mismatch", "La prueba no entrega lo prometido. Revisá si demuestra la causa, el método o el resultado que ofrecés.")
    answer = timeline.locate_result(proof)
    if not answer or (answer.section == OPENING and item.get("mode") != "direct"):
        reject("proof.anchor", "Citá la frase o toma de esta versión que lo demuestra antes del pedido.")
        return None
    check_origin(timeline, proof, answer, script["forma"], reject)
    return answer


def check_quantities(timeline, review, item, linked_proofs, reject, flag):
    """Spot measurements outside the submitted proof, including an opening's own card.

    Additional claims can be shared by the body or specific to a recording.
    Figurative speech and units that are not measurements need editorial context.
    """
    for owner in (review, item):
        claims = owner.get("claims", [])
        if not isinstance(claims, list):
            reject("claim.format", "Usá una lista de afirmaciones con su respaldo.")
            continue
        for claim in claims:
            point = timeline.locate(claim)
            if not point:
                reject("claim.anchor", "Citá la cifra o promesa tal como aparece en esta versión.")
                continue
            check_origin(timeline, claim, point, None, reject)
            linked_proofs.append(claim)
    for proof in linked_proofs:
        check_hours(timeline, timeline.locate(proof), flag)
    for section, fields in timeline.fields.items():
        for field in ("text", "card"):
            text = fields[field][0]
            supported = [match_quote(text, clean(proof.get("quote"))) for proof in linked_proofs
                         if proof.get("at") == section and proof.get("field", "text") == field]
            loose = [amount.literal for amount in amounts(text)
                     if not any(span and span.start() <= amount.start and amount.end <= span.end() for span in supported)]
            if loose:
                flag(f"claim.{section}.{field}", f"«{'», «'.join(loose)}» queda fuera de la prueba. Citá el dato y su "
                     "condición en «claims», acotá lo que afirmás o explicá si se usa en sentido figurado.")


def check_hours(timeline, answer, flag):
    """A photo taken at 23 cannot show where a car was from 9 to 17, even when the quote is exact."""
    spans = [span for fields in timeline.fields.values() for field in ("text", "card") for text in fields[field]
             for span in hours_between(text)]
    outside = hours_outside(answer.quote, spans) if answer else []
    if outside:
        flag("proof.hours", f"La prueba habla de «{'», «'.join(outside)}» y el horario que cuenta el guion no lo incluye. "
             "Buscá una prueba de ese horario o acotá lo que concluís.")
