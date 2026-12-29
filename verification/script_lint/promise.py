"""Contrast what a piece announces with what it delivers and how far the idea really got."""
import re

from .evidence import EXAMPLE
from .patterns import CARDINALS
from .timeline import OPENING, clean

DAYS_A_WEEK = 7
PROMISES = (OPENING, "titulo", "D")
OPERATIVE = {"documented", "demo"}
NUMBER = r"\d+|" + "|".join(CARDINALS[2:])
ANNOUNCED = re.compile(
    rf"(?<![\w.,])(?P<count>{NUMBER})\s+(?P<item>ideas|formas|maneras|pasos|errores|videos|reels|guiones|historias|"
    r"publicaciones|contenidos|piezas|consejos|trucos|ejemplos|razones|motivos|preguntas|mensajes|plantillas)\b")
CONTENT = re.compile(r"\b(?:ideas?|videos?|reels?|guiones|guion|historias?|publicaci(?:ón|ones)|contenidos?|piezas?|"
                     r"mensajes?|consejos?|trucos?)\b")
EVERY_DAY = re.compile(r"\b(?:todos los días|cada día|por día|a diario|diari(?:as?|os)|para (?:toda )?(?:la|una|tu) semana|"
                       r"toda la semana)\b")
WEEKLY = re.compile(r"\b(?:por semana|cada semana|semanal(?:es)?)\b")
AUTOMATIC = re.compile(r"\b(?:automátic[ao]s?|automáticamente|automatizaciones|automatización|automatizad[ao]s?|"
                       r"(?:se hace|se arma|se escribe|responde|trabaja|funciona) sol[oa])\b")
DENIED = re.compile(r"\b(?:no|sin|nunca)\b[^.?!]*$")


def _amount(text):
    return int(text) if text.isdigit() else CARDINALS.index(text)


def _surfaces(script, opening, timeline):
    """Everything the audience can read or hear next to this opening, with the name used in the notice."""
    for section, fields in timeline.fields.items():
        for field in ("text", "card"):
            for value in fields[field]:
                yield section, value
    yield "titulo", clean(script.get("titulo"))
    if "D" not in timeline.fields:
        yield "D", clean(script.get("descripcion"))


def _delivered(timeline, review):
    """Count distinct passages. The same quote twice is still one piece."""
    entries = review.get("delivers", [])
    points = []
    for anchor in entries if isinstance(entries, list) else [None]:
        point = timeline.locate_result(anchor, excluding=points)
        if not point or point.section == OPENING:
            return None
        points.append(point)
    return len(points)


def check_announcement(timeline, item, script, review, reject, flag):
    """An announced amount or frequency needs that many pieces, or an explicit adjustment."""
    counts, needed = {}, 0
    for section, text in _surfaces(script, timeline.opening, timeline):
        for match in ANNOUNCED.finditer(text):
            counts.setdefault(match["item"], {}).setdefault(_amount(match["count"]), section)
        if section in PROMISES and CONTENT.search(text):
            if EVERY_DAY.search(text):
                needed = DAYS_A_WEEK
            elif WEEKLY.search(text):
                needed = max(needed, 1)
    for name, amounts in counts.items():
        if len(amounts) > 1:
            places = " y ".join(f"{amount} en {section}" for amount, section in sorted(amounts.items()))
            flag("promise.count", f"Se anuncian cantidades distintas de {name}, {places}. Dejá una sola.")
    # A numbered list already cites each element through its pattern.
    listed = isinstance(item.get("pattern"), dict) and item["pattern"].get("id") == 9
    promised = [amount for amounts in counts.values() for amount, section in amounts.items() if section in PROMISES]
    if listed and not needed:
        return
    needed = max([needed, *promised])
    if not needed:
        return
    delivered = _delivered(timeline, review)
    if delivered is None:
        reject("promise.delivers", "Citá en «delivers» un fragmento distinto del desarrollo por cada pieza que entregás.")
    elif delivered < needed:
        flag("promise.enough", f"La promesa pide {needed} y el desarrollo entrega {delivered}. Sumá las que faltan, citalas en "
             "«delivers» o ajustá lo que promete la apertura.")


def check_status(timeline, proof, script, reject):
    """An idea that nobody has seen working can be told as an idea, never as something that already runs."""
    if proof.get("origin") in OPERATIVE:
        return
    for section, text in _surfaces(script, timeline.opening, timeline):
        claim = AUTOMATIC.search(text)
        if claim and not DENIED.search(text[:claim.start()]) and not EXAMPLE.search(text):
            reject("promise.status", f"En {section} se cuenta como algo que ya funciona solo y la prueba no lo muestra. "
                   "Mostralo funcionando, documentalo o decí que es una idea o un ejemplo.")
            return
