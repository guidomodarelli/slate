"""Check the shared purpose against what the audience can see in each version."""
import re

from closing_question import FORMATS, INTENTIONS, REQUEST_TYPES
from .constants import GUIDO_PROFILE
from .evidence import explained
from .timeline import OPENING, caption_request, clean, closing_can_show_result

AI_MENTION = re.compile(r"\b(?:ia|inteligencia artificial|chatgpt)\b")

# Benefits anyone could promise. They say nothing about what this piece lets the viewer decide.
GENERIC_BENEFIT = re.compile(
    r"\b(?:(?:conseguir|tener|atraer|captar|generar|ganar|lograr|sumar) (?:más |nuevos |nuevas )?(?:clientes|ventas|seguidores|consultas|alcance|dinero|plata)|"
    r"(?:vender|ganar|crecer|facturar) más|(?:hacer )?crecer (?:tu|su|el|un) (?:negocio|cuenta|marca|emprendimiento)|"
    r"(?:mejorar|potenciar|optimizar|transformar) (?:tu|su|el|un) (?:negocio|trabajo|productividad|marca|día a día)|"
    r"ahorrar tiempo|ser más productiv[oa]s?|(?:usar|usá|usando|aprovechar|aplicar) (?:la )?(?:ia|inteligencia artificial))\b"
)
CONNECTORS = {"para", "con", "que", "quien", "mira", "puede", "podés", "poder", "sus", "los", "las", "una", "uno", "más",
              "mejor", "así", "también", "gracias", "aprende", "aprendé", "persona", "alguien", "todo", "todos",
              "inteligencia", "artificial"}


# Only direct invitations at a sentence boundary. The reader resolves tone, examples and indirect offers.
SALES_INVITATION = re.compile(
    r"(?:^|[.!?…])\s*[¡¿]?(?:si querés\b[^.!?…,]*,\s*)?(?:contratame|contratanos|comprá (?:ahora|hoy)|"
    r"(?:reservá|agendá) (?:tu|una) (?:asesoría|consultoría|demo)|"
    r"(?:escribime|escribinos|contactame|contactanos) para (?:contratar|comprar|reservar|cotizar)\w*)\b"
)


AUTOMATIC_PUBLICATION = re.compile(r"\b(?:publicaci[oó]n autom[aá]tica|publicar autom[aá]ticamente|delegar (?:la publicaci[oó]n|tus reels))\b")
CUSTOMER_REVIEW = re.compile(
    r"\b(?:vos (?:revisás|aprobás)|(?:tenés que|podés|vas a) (?:revisar|aprobar)|revisá|aprobá) "
    r"(?:(?:cada|el|los|las|tus|todos los) (?:videos?|reels?|publicaci(?:ón|ones)|borrador(?:es)?)|solo lo que (?:la ia|la inteligencia artificial) marca)\b"
)


def delegated_publication(script, openings, review, report):
    """Flag direct assignments. The reviewer distinguishes a demonstration from the service being offered."""
    if script.get("profile", review.get("profile")) != GUIDO_PROFILE:
        return
    fields = [(f"G{i}", clean(item.get("dice"))) for i, item in enumerate(openings, 1)]
    fields.extend((f"B{i}", clean(item.get("texto"))) for i, item in enumerate(script.get("partes") or [], 1)
                  if isinstance(item, dict))
    endings = [script.get("cierre"), *(script.get("cierres_extra") or [])]
    fields.extend((f"C{i}", clean(text)) for i, text in enumerate(endings, 1))
    fields.append(("D", clean(script.get("descripcion"))))
    if not any(AUTOMATIC_PUBLICATION.search(text) for _, text in fields):
        return
    for label, text in fields:
        if any(not text[:match.start()].endswith("no ") for match in CUSTOMER_REVIEW.finditer(text)):
            report["warnings"].append(
                f"[{label} purpose.delegation] ¿Le devolvés la revisión al productor? Si es el servicio de publicación "
                "delegada, mostrá quién corrige el borrador antes de publicarlo. Conservá las citas y los ejemplos explícitos.")


def commercial_close(script, report):
    """Surface a possible change of intent once per ending, even before the first review."""
    if script.get("intencion") == "vender":
        return
    endings = [script.get("cierre"), *(script.get("cierres_extra") or [])]
    fields = [(f"C{index}", text) for index, text in enumerate(endings, 1)]
    fields.append(("D", script.get("descripcion")))
    for label, text in fields:
        if SALES_INVITATION.search(clean(text)):
            report["warnings"].append(
                f"[{label} purpose.sale] Hay una posible invitación de venta. ¿La pieza cumple su intención "
                "sin contratar? Revisá el contexto y quitá el pedido si desvía el cierre.")


def _generic(change):
    """A concrete situation next to the benefit makes the idea specific."""
    text = clean(change)
    rest = GENERIC_BENEFIT.sub(" ", text)
    return rest != text and not [word for word in _words(rest) if len(word) > 2 and word not in CONNECTORS]


def _words(value):
    return re.findall(r"\w+", clean(value).replace("_", " "))


def check_change(review, script, report):
    """Reject restated labels. Only an editorial read can assess the value of the outcome."""
    purpose = review.get("purpose")
    change = purpose.get("change") if isinstance(purpose, dict) else None
    labels = [review.get(key) for key in ("topic", "viewer", "subniche", "need")]
    if not closing_can_show_result(script):
        labels.extend([script.get("cierre"), *(script.get("cierres_extra") or [])])
    _, request = caption_request(script)
    if request:
        labels.append(request)
    intention, form, request_type = script["intencion"], script["forma"], script["pedido"].get("tipo")
    categories = (intention, form, request_type, INTENTIONS.get(intention), FORMATS.get(form),
                  REQUEST_TYPES.get(request_type))
    words = _words(change)
    if (not explained(change) or any(words == _words(label) for label in labels)
            or set(words).issubset(word for category in categories for word in _words(category))):
        report["errors"].append("[purpose.change] Explicá en una frase qué cambia para quien mira y para qué "
                                "le sirve. La categoría, el tema o el pedido final solos no alcanzan.")
    elif _generic(change):
        report["errors"].append("[idea.generic] Cualquier video podría prometer eso. Volvé a la idea y elegí qué puede "
                                "decidir esta persona al terminar y qué le vas a mostrar para que lo compruebe.")


def _visible(timeline, anchor, *, excluding=()):
    point = timeline.locate_result(anchor, excluding=excluding)
    return point if point and any(character.isalnum() for character in point.quote) else None


def _professional_example(timeline, script, review):
    """Only audience-facing mentions trigger Guido's rule. Production notes may also mention AI."""
    if script.get("profile", review.get("profile")) != GUIDO_PROFILE or script["intencion"] not in ("educar", "vender"):
        return False
    if any(AI_MENTION.search(clean(closing)) for closing in script.get("cierres_extra") or []):
        return True
    return any(AI_MENTION.search(value) for block in timeline.fields.values()
               for field in ("text", "card") for value in block[field])


def check_purpose(timeline, item, script, review, reject):
    """Locate the payoff, the commercial deliverable and the professional's decision when relevant."""
    if "purpose" in item or "deliverable" in item:
        reject("purpose.conflict", "El propósito y lo que vendés van una sola vez en la raíz de la revisión.")
    purpose = review.get("purpose")
    result = _visible(timeline, purpose)
    if not result:
        reject("purpose.result", "Citá la frase o escena donde se cumple el propósito sin depender del pedido final.")
    if script["intencion"] == "vender":
        if not _visible(timeline, review.get("deliverable")):
            reject("sale.deliverable", "Citá en el video qué ofrecés y qué recibe la persona antes de invitarla a actuar.")
        desire = item.get("desire")
        cue = _visible(timeline, desire)
        if (not cue or cue.section != OPENING or not explained(desire.get("why"))
                or _words(desire["why"]) == _words(cue.quote)):
            reject("sale.desire", "Citá la pista del deseo en la voz, placa o toma de esta apertura (G) "
                   "y explicá en why qué quiere conseguir la persona y cómo lo sugiere esa pista.")
    if not isinstance(purpose, dict) or not _professional_example(timeline, script, review):
        return
    work = purpose.get("manualWork")
    if not explained(work) or _words(work) == _words(purpose.get("change")):
        reject("purpose.work", "Identificá el trabajo manual que se ahorra y por qué aporta usar IA en esa tarea.")
    decision = _visible(timeline, purpose.get("humanDecision"), excluding=(result,) if result else ())
    if not decision:
        reject("purpose.decision", "Citá aparte dónde el profesional comprueba el resultado o toma la decisión.")
    occupied = tuple(point for point in (result, decision) if point)
    if not _visible(timeline, purpose.get("start"), excluding=occupied):
        reject("purpose.start", "Citá cómo se empieza desde cero. Mostrá qué adjuntar o qué servicio habría que configurar.")
