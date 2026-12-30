"""Flag recognisable changes of speaker and sales coaching before the editorial review."""
import re

from .constants import GUIDO_PROFILE
from .experience import check_permissions
from .timeline import clean

# High-signal forms only. A suffix rule would mark nouns like «auto» and «modelo».
FIRST_PERSON = re.compile(
    r"\b(?:yo|mí|me|conmigo|mi|mis|míos?|mías?|nosotr[oa]s|nos|nuestr[oa]s?|"
    r"soy|somos|tengo|tenemos|subo|subimos|escribo|escribimos|muestro|mostramos|"
    r"cotizo|cotizamos|vendo|vendemos|ofrezco|ofrecemos|reviso|revisamos|"
    r"confirmo|confirmamos|explico|explicamos|hago|hacemos|configuro|configuramos|"
    r"ayudo|ayudamos|armo|armamos|enseño|enseñamos|conecto|conectamos|"
    r"probé|probamos|hice|hicimos|leí|leímos|ensayé|ensayamos|aprendí|aprendimos)\b"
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
# An ordinal points back to a speaker only in the exchange introduced by the spoken opening.
TWO_SENDERS = re.compile(
    r"(?:estas )?dos (?:personas|clientas) te escribieron(?: hoy| ayer| el mismo día(?: que (?:subiste|publicaste) (?:un|el) (?:video|reel))?)?"
    r"(?:\. ¿cuál (?:de las dos )?(?:vino|te escribió) por (?:el|ese) (?:video|reel)\?|\.)?"
)
REPORTING_VERB = r"(?:te )?(?:dice|escribe|pregunta):?"
FIRST_REPLY = re.compile(rf"la primera {REPORTING_VERB} «[^«»]+»")
SECOND_REPLY = re.compile(rf"la segunda(?:,| {REPORTING_VERB}) «[^«»]+»")
SPEAKER = re.compile(
    rf"(?:^|[.!?…:]\s*)(?:mirá,? )?si (?:un cliente|una clienta|el cliente|la clienta) {REPORTING_VERB}\s*$|"
    r"^(?:comentario|mensaje|consulta) (?:simulad[oa]|fictici[oa]|original|real)\s*:\s*$|"
    r"(?:^|[.!?…:]\s*)(?:(?:después|luego),? )?(?:(?:el|la|un|una) )?(?:client[ea]|comprador(?:a)?|alguien|persona|"
    r"(?:mensaje|consulta|comentario) (?:original|(?:del|de la|de un|de una) (?:client[ea]|comprador(?:a)?)))"
    r"(?: (?:original|simulad[oa]|fictici[oa]|real))?"
    r"(?: (?:te |le |nos )?(?:dice|escribe|pregunta|pide|consulta|responde|dijo|escribió|preguntó)"
    r"(?: a guido)?)?\s*:?\s*$"
)
WORK_NOTES = re.compile(
    r"\b(?:yo )?(?:sacaría|quitaría|cortaría) (?:el principio|el comienzo|la introducción|el gancho)\b|"
    r"\b(?:asignar|asigná|asignale|asignales|dale|darle|poné|ponele|poneles) (?:una )?(?:letra|número) "
    r"(?:por|a cada) (?:conversación|chat|mensaje)\b|"
    r"\bel (?:hola|saludo) (?:queda|sigue|está) (?:pendiente|sin resolver)\b|"
    r"\b(?:retira|retirar|retirará) (?:un |el )?(?:(?:vehículo|auto) )?usado\b"
)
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
    captions = script.get("subtitulos")
    if isinstance(captions, str):
        yield "subtitulos", captions
    elif isinstance(captions, list):
        for index, item in enumerate(captions, 1):
            yield f"subtitulos.{index}", item.get("texto") if isinstance(item, dict) else item


def _exchange_narration(openings, fields):
    """The shared body needs the same antecedent in every opening. Keep all narration after each quote."""
    if not openings or not all(TWO_SENDERS.fullmatch(clean(opening.get("dice"))) for opening in openings):
        return {}
    first = clean(fields.get("B1"))
    reply = FIRST_REPLY.match(first)
    if not reply:
        return {}
    remainder = first[reply.end():]
    narration = {"B1": remainder}
    if remainder in ("", "."):
        second = clean(fields.get("B2"))
        reply = SECOND_REPLY.match(second)
        if reply:
            narration["B2"] = second[reply.end():]
    return narration


def _personal(value):
    """Leave out what a character says. A line that is only a quote still belongs to the narrator."""
    text = clean(value)
    narration = QUOTED.sub(lambda match: " " if SPEAKER.search(text[:match.start()]) else match.group(), text)
    return FIRST_PERSON.search(narration)


def check_channel(script, openings, flag):
    """Any profile. The advice stays wide unless it depends on where the question arrives."""
    for location, value in _published_text(script, openings):
        if IN_PERSON_QUESTION.search(clean(value)):
            flag(f"{location} channel.narrow", "Pedir que la pregunta sea en persona deja afuera las demás. "
                 "Probá «cuando un cliente te pregunta algo» o explicá por qué el consejo depende de ese canal.")


def check_voice(packet, review, experiences, report, flag):
    """Keep scoped permissions separate from ordinary editorial decisions."""
    script = packet["script"]
    profile = script.get("profile", review.get("profile"))
    fields = list(_published_text(script, packet["openings"]))
    published = dict(fields)
    checked = check_permissions(packet, review, published, experiences, report, _personal)
    if not isinstance(profile, str) or profile.split("/")[0] != GUIDO_PROFILE:
        return
    narration = _exchange_narration(packet["openings"], published)
    for location, value in fields:
        text = clean(value)
        if location not in checked and _personal(narration.get(location, value)):
            report["errors"].append(f"[{location} profile.voice] Hablale de vos al público, identificá al personaje "
                                    "o comprobá la experiencia y el permiso de esta pieza.")
        if WORK_NOTES.search(text):
            flag(f"{location} profile.notes", "Revisá si se filtró una instrucción, hipótesis o frase de dictado. "
                 "Mostrá el caso con palabras de quien habla. Conservá las citas literales autorizadas.")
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
