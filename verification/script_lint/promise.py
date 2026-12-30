"""Contrast what a piece announces with what it delivers and how far the idea really got."""
import re

from .patterns import CARDINALS
from .timeline import OPENING, clean, shot_actions

DAYS_A_WEEK = 7
DAYS_A_MONTH = 30
PROMISES = (OPENING, "titulo", "D")
OPERATIVE = {"documented", "demo"}
NUMBER = r"\d+|" + "|".join(CARDINALS[2:])
ANNOUNCED = re.compile(
    rf"(?<![\w.,])(?P<count>{NUMBER})\s+(?:(?:buen[ao]s|nuev[ao]s|grandes|simples|cort[ao]s|distint[ao]s)\s+)?(?P<item>ideas|formas|maneras|pasos|errores|videos|reels|guiones|historias|"
    r"publicaciones|contenidos|piezas|consejos|trucos|ejemplos|razones|motivos|preguntas|plantillas|mensajes(?=\s+(?:para|list[ao]s)))\b")
# «Caminé dos pasos» is how far someone moved, not a method in two steps.
WALKED = re.compile(rf"\b(?:camin|avan[zc]|retroced)\w+\s+(?:{NUMBER})\s+pasos\b")
CONTENT = re.compile(r"\b(?:ideas?|videos?|reels?|guiones|guion|historias?|publicaci(?:ón|ones)|contenidos?|piezas?|"
                     r"consejos?|trucos?)\b")
PER_DAY = r"(?:todos los días|cada día|por día|al día|a diario|diari(?:as?|os))"
DAILY_RATE = re.compile(rf"\s+{PER_DAY}\b")
IMPLIED_RATE = re.compile(rf"\b(?:y|o) (?:otr[oa]s )?(?P<count>uno|una|{NUMBER}) (?:más )?(?:diario|{PER_DAY})\b")
WEEK = r"(?:toda )?(?:la|una|tu) semana"
MONTH = r"(?:todo )?(?:el|un|tu) mes"
EVERY_DAY = re.compile(rf"\b(?:{PER_DAY}|{CONTENT.pattern} diario|para {WEEK}|toda la semana)\b")
EVERY_MONTH = re.compile(rf"\b(?:(?:para|durante) {MONTH}|todo el mes)\b")
PERIOD_TOTAL = re.compile(
    rf"(?:{ANNOUNCED.pattern}|(?P<single>\b(?:un|una|1) {CONTENT.pattern}))\s+para (?:{WEEK}|{MONTH})\b")
WEEKLY = re.compile(r"\b(?:por semana|cada semana|semanal(?:es)?)\b")
AUTOMATIC = re.compile(
    r"\b(?:(?P<label>automátic[ao]s?|automáticamente|automatizaciones|automatización|automatizad[ao]s?)|"
    r"(?:se (?!queda|quedó|siente|sintió)\w+|(?:responde|contesta|trabaja|funciona|publica|aprende|escribe|edita|investiga|"
    r"manda|envía|carga|completa|corrige|mejora|graba|vende|cotiza|agenda|anda|avisa|mide|ajusta|crea|sale|hace|genera|"
    r"arma|resuelve)n?)(?: en un[ao]? \w+)? "
    # «Publica solo los martes» means only on Tuesdays. The feminine and the plural never read that way.
    r"(?:solas?|solos|solo(?=\s*(?:[^\w\s]|$|(?:y|e|mientras|desde|todos|todas|cada|toda|todo)\b))))(?!\w)")
# Only a denial of that same verb counts. «Sin que toques nada la app responde sola» still claims it.
DENIED = re.compile(r"\b(?:(?:no|ni|nunca|tampoco)\s+(?:siempre\s+)?(?:(?:lo|la|los|las|le|les|te|me)\s+)?|ningun[ao]?\s+\w+\s+|ningún\s+\w+\s+)$")
# «No es del todo automático» denies it. In «no hacés nada y es automático» the denial belongs to another verb.
DENIED_LABEL = re.compile(
    r"(?:\bsin\s+(?:(?:tener|usar|nada|un|una|ningún|ninguna)\s+)*|"
    r"(?:\b(?:no|nunca|tampoco|ningún|ninguna)|(?:^|[,;:])\s*nada)\s+(?:(?!(?:y|que|porque|pero|solo)\b)\w+\s+){0,4})$")
# A label on the input alone says nothing about the process acting on it.
PROCESS = r"(?:proceso|flujo|automatización|escena|sistema|funcionamiento)"
ILLUSTRATION = r"(?:ejemplo(?: inventado)?|simulación|simulad[ao]|fictici[oa]|hipotétic[ao])"
PROCESS_LABEL = re.compile(
    rf"\b{PROCESS} (?:como |de )?{ILLUSTRATION}\b|"
    rf"\b{ILLUSTRATION} (?:del |de (?:(?:la|un|una) )?){PROCESS}\b|^{ILLUSTRATION}[.!]?$")
HYPOTHESIS = re.compile(r"\b(?:imaginá|supongamos) (?:un(?:a)? [\w ]+? )?que\b")
# «Y responde sola» can still belong to the imagined app. «Y la app ya responde sola» asserts a current fact.
CLAUSE_BREAK = re.compile(
    r"[,;:]|\b(?:pero|sin embargo|en realidad|en la realidad|y (?:(?:(?:la|el|las|los|mi|tu) )?\w+ )?(?:hoy|ahora|ya))\b")
SENTENCE = re.compile(r"[^.?!]+[.?!]*")
QUESTION = "?"
OFFER = re.compile(r"\b(?:querés|quieres|necesitás|buscás|te gustaría|te sirven?|cuáles son|cómo (?:conseguir|crear|hacer))\b")
EXPLICIT_OFFER = re.compile(r"(?<!no )\bte (?:doy|dejo|muestro|traigo|comparto)\b")
MIN_PIECE_WORDS = 2

# Specific statements worth a second reading. Commercial evidence still needs a reader.
COMMERCIAL_RESULT = r"(?:consultas?|clientes?|ventas?|ingresos?|facturación|trabajo|alcance|mensajes?)"
RESULT_MODIFIER = rf"(?:(?:más|un|una|{NUMBER})\s+)?(?:nuev[oa]s\s+)?"
COMMERCIAL_GUARANTEE = re.compile(
    rf"\b(?:{COMMERCIAL_RESULT}\s+garantizad[oa]s?|"
    rf"garantiz(?:amos|o|ás)\s+{RESULT_MODIFIER}{COMMERCIAL_RESULT}|"
    rf"te\s+(?:consigo|conseguimos|aseguro|aseguramos|garantizo|garantizamos|traigo|traemos)\s+"
    rf"{RESULT_MODIFIER}{COMMERCIAL_RESULT}|"
    rf"(?:hago|hacemos) que te lleguen\s+{RESULT_MODIFIER}{COMMERCIAL_RESULT}|"
    rf"vas a tener\s+{RESULT_MODIFIER}{COMMERCIAL_RESULT}(?: todos los meses| cada mes| sí o sí)|"
    r"dejás de preguntarte si (?:el mes que viene|mañana) (?:te )?entra trabajo)\b"
)
REFUTED_QUOTE = re.compile(
    r'(?:«[^»]+»|“[^”]+”|"[^"]+")\s+(?:es (?:falso|mentira|una (?:mentira|promesa falsa|garantía sin respaldo))|no es cierto)\b'
)
DENIED_GUARANTEE = re.compile(
    r"\b(?:sin|(?:no|nunca)\s+(?:(?:te|les?|se|nos)\s+)?"
    r"(?:hay|habrá|hubo|existen|existirán|son|serán|fueron|prometo|prometemos|ofrezco|ofrecemos))\s+$"
)
FOLLOWUP_QUESTION = re.compile(r",\s*¿?\s*(?:te interesa|te sirve|querés|te gustaría|qué decís|no)\b[^,¿.?!]*\?")
COMMERCIAL_SENTENCE = re.compile(rf"¿[^?]*[?]?|[^¿.?!]+?(?:{FOLLOWUP_QUESTION.pattern}|[.?!]+|(?=¿|$))")
CONDITIONAL_CLAIM = re.compile(r"^(?:y )?si\b")


def check_commercial_guarantees(script, openings, report):
    """Point to the exact public surface when wording suggests a guaranteed business result."""
    surfaces = [("titulo", "título", script.get("titulo")), ("D", "descripción", script.get("descripcion"))]
    endings = [script.get("cierre"), *(script.get("cierres_extra") or [])]
    surfaces.extend((f"C{index}", "cierre", ending) for index, ending in enumerate(endings, 1))
    surfaces.extend(("C1", "toma", shot) for shot in shot_actions(script.get("cierre_tomas")))
    for prefix, blocks, fields in (
        ("G", openings, {"dice": "voz", "placa": "placa"}),
        ("B", script.get("partes") or [], {"texto": "voz", "pantalla": "placa"}),
    ):
        for index, block in enumerate(blocks, 1):
            if isinstance(block, dict):
                label = f"{prefix}{index}"
                surfaces.extend((label, name, block.get(field)) for field, name in fields.items())
                surfaces.extend((label, "toma", shot) for shot in shot_actions(block.get("tomas")))
    seen = set()
    for label, field, value in surfaces:
        text = REFUTED_QUOTE.sub("", clean(value))
        # A follow-up question can accompany a statement. Keep the statement and its condition together.
        for sentence in COMMERCIAL_SENTENCE.finditer(text):
            claim = sentence.group().strip()
            if claim.startswith("¿"):
                continue
            tag = FOLLOWUP_QUESTION.search(claim)
            if tag:
                claim = claim[:tag.start()]
                if CONDITIONAL_CLAIM.match(claim):
                    claim = claim.partition(",")[2]
            if QUESTION in claim:
                continue
            for match in COMMERCIAL_GUARANTEE.finditer(claim):
                key = (label, field, match.group())
                prefix = claim[:match.start()]
                if key in seen or DENIED.search(prefix) or DENIED_GUARANTEE.search(prefix):
                    continue
                seen.add(key)
                report["warnings"].append(
                    f"[{label} sale.guarantee] «{match.group()}» puede sonar a un resultado asegurado ({field}). "
                    "Si se cumple lo acordado y nadie escribe, ¿qué parte del guion quedaría desmentida? "
                    "Mostrá lo que se puede comprobar y expresá el resultado comercial como un objetivo."
                )


def _amount(text):
    return int(text) if text.isdigit() else CARDINALS.index(text)


def _surfaces(script, opening, timeline):
    """Everything the audience can read or hear next to this opening, with the name used in the notice."""
    for section, fields in timeline.fields.items():
        for field in ("text", "card"):
            for value in fields[field]:
                yield section, value
    # Alternatives can introduce a claim, but only the selected closing belongs to the timed evidence.
    for index, closing in enumerate(script.get("cierres_extra") or [], 2):
        yield f"C{index}", clean(closing)
    yield "titulo", clean(script.get("titulo"))
    if "D" not in timeline.fields:
        yield "D", clean(script.get("descripcion"))


def _delivered(timeline, review):
    """Count distinct passages. The same quote twice is still one piece."""
    entries = review.get("delivers", [])
    points = []
    for anchor in entries if isinstance(entries, list) else [None]:
        point = timeline.locate_result(anchor, excluding=points)
        if not point or point.section == OPENING or len(re.findall(r"\w+", point.quote)) < MIN_PIECE_WORDS:
            return None
        points.append(point)
    return len(points)


def check_announcement(timeline, item, script, review, reject, flag):
    """An announced amount or frequency needs that many pieces, or an explicit adjustment."""
    counts, needed, promised = {}, 0, []
    for section, text in _surfaces(script, timeline.opening, timeline):
        text = WALKED.sub("", text)
        for sentence in SENTENCE.finditer(text):
            offer = sentence.group()
            # A total covers only its own period. A second offer can still promise a daily video.
            remainder = PERIOD_TOTAL.sub(" ", offer)
            month = EVERY_MONTH.search(remainder)
            period = DAYS_A_MONTH if month else DAYS_A_WEEK if EVERY_DAY.search(remainder) else 1 if WEEKLY.search(offer) else 0
            explicit = EXPLICIT_OFFER.search(offer)
            if (period or remainder != offer) and QUESTION in offer and not (OFFER.search(offer) or explicit):
                continue
            # Context in the body can contradict the headline. Only an explicit offer adds a delivery requirement.
            promises = section in PROMISES or explicit
            if promises and any(total["single"] for total in PERIOD_TOTAL.finditer(offer)):
                promised.append(1)
            for match in ANNOUNCED.finditer(text, *sentence.span()):
                amount = _amount(match["count"])
                if DAILY_RATE.match(text, match.end(), sentence.end()):
                    amount *= DAYS_A_MONTH if month else DAYS_A_WEEK
                counts.setdefault(match["item"], {}).setdefault(amount, []).append(section)
                if promises:
                    promised.append(amount)
            if promises and CONTENT.search(offer):
                if remainder != offer:
                    for rate in IMPLIED_RATE.finditer(remainder):
                        amount = 1 if rate["count"] in ("uno", "una") else _amount(rate["count"])
                        promised.append(amount * (DAYS_A_MONTH if month else DAYS_A_WEEK))
                if CONTENT.search(remainder):
                    needed = max(needed, period)
    for name, amounts in counts.items():
        if len(amounts) > 1:
            places = " y ".join(f"{amount} en {sections[0]}" for amount, sections in sorted(amounts.items()))
            flag("promise.count", f"Se anuncian cantidades distintas de {name}, {places}. Dejá una sola.")
    # A numbered list already cites each element through its pattern.
    listed = isinstance(item.get("pattern"), dict) and item["pattern"].get("id") == 9
    if listed and not needed:
        return
    needed = max([needed, *promised])
    if not needed:
        return
    delivered = _delivered(timeline, review)
    if delivered is None:
        reject("promise.delivers", "Citá en «delivers» un fragmento distinto del desarrollo, de dos palabras o más, por cada pieza que "
                                   "entregás.")
    elif delivered < needed:
        flag("promise.enough", f"La promesa pide {needed} y el desarrollo entrega {delivered}. Sumá las que faltan, citalas en "
             "«delivers» o ajustá lo que promete la apertura.")


def _illustrative(text, claim):
    """A fictitious input can still be used to claim a real automation."""
    prefix = CLAUSE_BREAK.split(text[:claim.start()])[-1]
    return bool(PROCESS_LABEL.search(text.strip()) or HYPOTHESIS.search(prefix))


def _labelled(timeline, section):
    """The image of the same block can say it is an example, so the voice does not have to repeat it."""
    fields = timeline.fields.get(section, {})
    return any(PROCESS_LABEL.search(value.strip()) for field in ("card", "shot") for value in fields.get(field, []))


def check_status(timeline, proof, script, flag):
    """An idea that nobody has seen working can be told as an idea, never as something that already runs."""
    if proof.get("origin") in OPERATIVE:
        return
    for section, text in _surfaces(script, timeline.opening, timeline):
        if _labelled(timeline, section):
            continue
        if any(not (DENIED_LABEL if claim["label"] else DENIED).search(sentence[:claim.start()])
               and not _illustrative(sentence, claim)
               for sentence in SENTENCE.findall(text) for claim in AUTOMATIC.finditer(sentence)):
            flag("promise.status", f"En {section} se cuenta como algo que ya funciona solo y la prueba no lo muestra. "
                 "Mostralo funcionando, documentalo o decí que es una idea o un ejemplo.")
            return
