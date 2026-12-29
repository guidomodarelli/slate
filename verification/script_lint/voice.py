"""Flag recognisable changes of speaker and sales coaching before the editorial review."""
import re

from .constants import GUIDO_PROFILE, MULTITAS_PROJECT
from .timeline import clean

# High-signal forms only. A suffix rule would mark nouns like «auto» and «modelo».
FIRST_PERSON = re.compile(
    r"\b(?:yo|mí|me|conmigo|mi|mis|míos?|mías?|nosotr[oa]s|nos|nuestr[oa]s?|"
    r"soy|somos|tengo|tenemos|subo|subimos|escribo|escribimos|muestro|mostramos|"
    r"cotizo|cotizamos|vendo|vendemos|ofrezco|ofrecemos|reviso|revisamos|"
    r"confirmo|confirmamos|explico|explicamos|hago|hacemos|configuro|configuramos|"
    r"ayudo|ayudamos|armo|armamos|enseño|enseñamos|conecto|conectamos|"
    r"probé|probamos|aprendí|aprendimos)\b"
)
# Unambiguous forms only. «Mira» or «cuentas» are also valid outside the tú form.
FOREIGN_DIALECT = re.compile(
    r"\b(?:tú|ti|contigo|vosotr[oa]s|vuestr[oa]s?|"
    r"tienes|puedes|quieres|eres|sabes|necesitas|debes|vienes|dices|sientes|piensas|prefieres|pides|"
    r"sigues|entiendes|encuentras|pierdes|vendes|recibes|respondes|construyes|crees|buscas|"
    r"escríbe(?:me|le|lo|la)|imagínate|cuéntame|dime|mándame|envíame|sígueme|llámame|déjame|"
    r"guárdal[oa]|compártel[oa]|pruébal[oa]|descúbrel[oa]|pídel[oa]|hazl[oa]|ponl[oa]|haz|"
    r"coches?|ordenador(?:es)?|vídeos?|aparcar)\b"
)
IN_PERSON = r"(?:en persona|cara a cara|presencial(?:mente)?|personalmente)"
ASKING = r"(?:pregunt\w*|consult\w*|pid[ea]\w*|escrib\w*)"
# Only the pair limits the advice. «Atendés en persona» alone can be a fact of the business.
IN_PERSON_QUESTION = re.compile(rf"\b{ASKING}\b[^.?!]*\b{IN_PERSON}\b|\b{IN_PERSON}\b[^.?!]*\b{ASKING}\b")
QUOTED = re.compile(r"«[^«»]*»")
FLEET = re.compile(
    r"\b(?:(?:una|la|esa|tu|de|esta|cada|su|para|cotizar|asegurar) flota|flotas|"
    r"flota de (?:autos|vehículos|camionetas|utilitarios)|"
    r"(?:autos?|vehículos?|utilitarios?|camionetas?) (?:de (?:una |la )?empresas?|empresariales?))\b"
)
SALES_COACHING = re.compile(
    r"\b(?:qué (?:responder|contestar|decir)(?:le)? cuando te (?:piden|preguntan) (?:el )?precio|"
    r"(?:primera|próxima) pregunta para (?:cuando (?:te )?toque llamar|la llamada)|"
    r"que te diga qué (?:decir|contestar|responder)le al cliente)\b"
)


def _published_text(script, openings):
    """Visit each shared field once, including the caption of a spoken reel."""
    yield "titulo", script.get("titulo")
    for number, opening in enumerate(openings, 1):
        yield f"G{number}", opening.get("dice")
        yield f"G{number}.placa", opening.get("placa")
    for number, part in enumerate(script.get("partes", []), 1):
        yield f"B{number}", part.get("texto")
        yield f"B{number}.pantalla", part.get("pantalla")
    for number, closing in enumerate([script.get("cierre"), *(script.get("cierres_extra") or [])], 1):
        yield f"C{number}", closing
    yield "D", script.get("descripcion")


def _narration(text):
    """Leave out what a character says. A line that is only a quote still belongs to the narrator."""
    outside = QUOTED.sub(" ", text)
    return outside if any(character.isalnum() for character in outside) else text


def check_channel(script, openings, flag):
    """Any profile. The advice stays wide unless it depends on where the question arrives."""
    for location, value in _published_text(script, openings):
        if IN_PERSON_QUESTION.search(clean(value)):
            flag(f"{location} channel.narrow", "Pedir que la pregunta sea en persona deja afuera las demás. "
                 "Probá «cuando un cliente te pregunta algo» o explicá por qué el consejo depende de ese canal.")


def check_voice(script, openings, review, flag):
    """Limit the speaker's preferences to his profiles. Allow a documented false positive."""
    profile = script.get("profile", review.get("profile"))
    if profile not in (GUIDO_PROFILE, MULTITAS_PROJECT):
        return
    fields = list(_published_text(script, openings))
    for location, value in fields:
        text = clean(value)
        if FIRST_PERSON.search(_narration(text)):
            flag(f"{location} profile.voice", "Posible primera persona. Hablale de vos al público o contá el caso en tercera persona.")
        foreign = list(dict.fromkeys(FOREIGN_DIALECT.findall(text)))
        if foreign:
            words = ", ".join(f"«{word}»" for word in foreign)
            flag(f"{location} profile.dialect", f"Pasá a español rioplatense {words}. Una cita exacta se conserva y se justifica.")
        if profile == GUIDO_PROFILE and SALES_COACHING.search(text):
            flag(f"{location} profile.role", "Guido aplica IA a procesos. Mostrá qué trabajo resuelve y dejá la conversación comercial al profesional.")
    if profile == GUIDO_PROFILE:
        fields.extend((field, review.get(field)) for field in ("viewer", "subniche", "topic", "need"))
        for location, value in fields:
            if FLEET.search(clean(value)):
                flag(f"{location} profile.niche", "Para Guido, las piezas sobre seguros se enfocan en autos particulares.")
