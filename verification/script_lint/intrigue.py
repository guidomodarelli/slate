"""Editorial signals. An author can explain a deliberate choice, never waive a missing proof."""
import re

from .constants import INTRIGUE_MODE
from .evidence import check_quantities, meaningful, resolve
from .timeline import CLOSING, OPENING, longest_gap, match_quote, clean

# Prompts from the 45-second study's checklist, not hard limits or evidence of causation.
OPENING_REVIEW_SECONDS = 7
GAP_REVIEW_SECONDS = 10
CAUSE = re.compile(r"\b(?:por qué|a qué se debe|qué provocó|cómo (?:es posible|puede ser|te va a llegar))\b")
EXPLAINS = re.compile(r"\b(?:porque|se debe a|la causa|por eso|provocó|al cambiar|por culpa de)\b")
DOUBLE_CHARGE = re.compile(r"\b(?:(?:cobran|cobraron|pagar|pagaste) (?:dos veces|de más)|cobro duplicado)\b")


def opening_signals(opening, proof=None):
    """Detect risks in the words themselves, even before an author has chosen the evidence type."""
    text = clean(opening["dice"])
    if text.count("?") > 1:
        yield "intrigue.focus", "Hay dos preguntas o más en la apertura. Comprobá que se espere una sola respuesta."
    if CAUSE.search(text) and (not proof or proof.get("kind") != "cause" or
                               not (EXPLAINS.search(clean(proof.get("quote"))) or proof.get("origin") == "demo")):
        yield "intrigue.cause", "La pregunta parece pedir una causa. Identificá qué explica cómo ocurrió o acotá el gancho."
    if DOUBLE_CHARGE.search(text) and (not proof or proof.get("kind") != "outcome"):
        yield "intrigue.outcome", "La pregunta sugiere un cobro. Comparar fechas o fotos no demuestra cuánto se cobró."


def _early_reveal(timeline, proof, answer, reject, flag):
    reveal = clean(proof.get("reveal", answer.quote))
    if not match_quote(answer.quote, reveal):
        reject("intrigue.reveal", "Indicá qué fragmento exacto de la respuesta se quiere reservar.")
        return
    for section, fields in timeline.fields.items():
        if section == answer.section:
            if proof.get("field", "text") == "text" and any(match_quote(card, reveal) for card in fields["card"]):
                flag("intrigue.spoiler", f"El texto de {section} contiene la respuesta. Sincronizalo con la voz.")
            break
        if any(match_quote(text, reveal) for field in ("card", "text") for text in fields[field]):
            flag("intrigue.spoiler", f"El texto de {section} ya adelanta la respuesta de {answer.section}.")
            return


def _follow_ups(timeline, item, proofs, script, reject, flag):
    follow_ups = item.get("next", [])
    if not isinstance(follow_ups, list):
        reject("intrigue.chain", "Cada pregunta siguiente necesita una pista y una respuesta.")
        return
    for link in follow_ups:
        if not isinstance(link, dict) or not meaningful(link.get("promise")):
            reject("intrigue.chain", "¿Qué quiere descubrir la persona después de esta pista?")
            continue
        start = timeline.locate(link.get("trigger"))
        if not start or start.section in (OPENING, CLOSING):
            reject("intrigue.trigger", "Señalá la palabra o toma del desarrollo que abre la próxima duda.")
            continue
        end = resolve(timeline, proofs, link, script, reject)
        if end and not end.follows(start):
            reject("intrigue.order", "La respuesta debe llegar después de la pista, en la misma versión.")
        elif end:
            proof = proofs[link["answer"]]
            _early_reveal(timeline, proof, end, reject, flag)
            yield start.start, end.end, proof


def check_curiosity(timeline, item, review, script, answer, trigger, row, reject, flag):
    """Follow actual triggers and answers rather than counting question marks or imposing suspense."""
    proofs = review["proofs"]
    proof = proofs[item["answer"]]
    for code, message in opening_signals(timeline.opening, proof):
        flag(code, message)
    if "belief" in item and not timeline.locate(item.get("belief")):
        reject("intrigue.belief", "Citá la creencia de partida si la usás. No se la atribuyas al público sin respaldo.")
    elif "belief" not in item and script["forma"] in ("mito", "objecion"):
        flag("intrigue.belief", "Ubicá la creencia u objeción de partida y comprobá que sea la del público.")
    links = list(_follow_ups(timeline, item, proofs, script, reject, flag))
    check_quantities(timeline, review, item, [proof, *(link[2] for link in links)], reject, flag)
    if item.get("mode") == "direct":
        return
    clue = timeline.locate(item.get("clue"))
    if item.get("mode") == INTRIGUE_MODE and (not clue or clue.section != OPENING):
        reject("intrigue.clue", "Ubicá la pista inicial en la voz, la placa o la primera toma.")
    _early_reveal(timeline, proof, answer, reject, flag)
    if timeline.silent or not trigger:
        return
    if trigger.start > OPENING_REVIEW_SECONDS:
        flag("intrigue.late", f"La primera duda aparece cerca de {trigger.start:.1f} s. Revisá la entrada.")
    intervals = [(trigger.start, answer.end), *((start, end) for start, end, _ in links)]
    gap = longest_gap(timeline.duration, intervals)
    row["longestGap"] = gap
    row["questions"] = len(intervals)
    if gap["seconds"] > GAP_REVIEW_SECONDS:
        flag("intrigue.gap", f"De {gap['from']} a {gap['to']} s no queda una duda abierta. "
             "Revisá si hace falta ese tramo para usar la respuesta o si conviene terminar antes.")
