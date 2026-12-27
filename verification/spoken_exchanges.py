"""Find places to inspect, never infer from speech whether an interaction is visible."""
from dataclasses import dataclass
from pathlib import Path
import re

from editorial_lint.concepts import WORD_PUNCTUATION
from editorial_lint.constants import CONCEPT_BREAK_SECONDS

EXCHANGE_CODE = "story.exchange"
RECIPIENTS = {"me", "te", "le", "les", "nos"}
DIRECT_OBJECTS = {"lo", "la", "los", "las"}
SPEAKERS = {"alguien", "él", "ella", "ellos", "ellas", "cliente", "clienta", "clientes", "clientas"}
# Deliberately narrow. A bare noun such as «pregunta» is not evidence of a conversation.
SPEECH = set("""
    pregunta preguntan preguntás preguntas pregunto preguntó preguntaron pregunté
    pide piden pedís pides pido pidió pidieron pedí
    dice dicen decís dices digo dijo dijeron dijiste
    contesta contestan contestás contestas contesto contestó contestaron
    responde responden respondés respondes respondo respondió respondieron
    entrega entregan entregás entregas entrego entregó entregaron
    manda mandan mandás mandas mando mandó mandaron
    muestra muestran mostrás muestras muestro mostró mostraron
    envía envían enviás envías envío envió enviaron
    explica explican explicás explicas explico explicó explicaron
    ofrece ofrecen ofrecés ofreces ofrezco ofreció ofrecieron
    devuelve devuelven devolvés devuelves devuelvo devolvió devolvieron
""".split())
DIRECT_ACTION = set("""
    asesora asesoran asesorás asesoras asesoro asesoró asesoraron
    atiende atienden atendés atiendes atiendo atendió atendieron
    ayuda ayudan ayudás ayudas ayudo ayudó ayudaron
""".split())
REFLEXIVE = {"me": {"pregunto", "pregunté", "digo"}, "te": {"preguntás", "preguntas", "decís", "dices"}}
ASK = {"hace", "hacen", "hacés", "haces", "hago", "hice", "hizo", "hicieron", "hiciste"}
INFINITIVE = re.compile(
    r"(?:preguntar|pedir|contestar|responder|entregar|mostrar|decir|devolver|mandar|enviar|asesorar)"
    r"(?:me|te|le|les|nos)"
)
PHRASE_END = tuple(".!?…;:,")
CONTEXT_WORDS = 5
TIME_PRECISION = 2


@dataclass(frozen=True)
class Exchange:
    """The verb's time identifies an exchange independently of the planned shots."""
    at: float
    phrase: str

    @property
    def question(self):
        return (f"«{self.phrase}». ¿Quién inicia, cómo lo recibe la otra parte y qué cambia? "
                "Si conviene narrarlo, compará con una acción posible en ese tiempo.")


def spoken_exchanges(words):
    """Yield one cue per verb, retaining a short context without crossing a sentence or pause."""
    tokens = [word.text.casefold().strip(WORD_PUNCTUATION) for word in words]

    def linked(index):
        return (index > 0 and not words[index - 1].text.rstrip("»”\"").endswith(PHRASE_END)
                and words[index].start - words[index - 1].end <= CONCEPT_BREAK_SECONDS)

    for index, token in enumerate(tokens):
        previous = tokens[index - 1] if linked(index) else ""
        # In «me lo piden» the recipient precedes the object. Retain both in the prompt.
        start = index - 1
        if previous in DIRECT_OBJECTS and linked(start) and tokens[start - 1] in RECIPIENTS:
            start -= 1
        subject = tokens[start] if previous else ""
        if token in REFLEXIVE.get(subject, ()):
            continue
        question = (token in ASK and tokens[index + 1:index + 3] in (["una", "pregunta"], ["una", "consulta"])
                    and linked(index + 1) and linked(index + 2))
        exchange = (subject in RECIPIENTS and (token in SPEECH or question)
                    or subject in SPEAKERS and token in SPEECH
                    or previous in DIRECT_OBJECTS and token in DIRECT_ACTION)
        if INFINITIVE.fullmatch(token):
            start = index
        elif not exchange:
            continue
        stop = index + 1
        while stop < len(tokens) and stop <= index + CONTEXT_WORDS and linked(stop):
            stop += 1
        phrase = " ".join(word.text for word in words[start:stop]).strip(WORD_PUNCTUATION)
        yield Exchange(round(words[index].start, TIME_PRECISION), phrase)


def review_exchanges(transcript):
    """Prompt the editor before Kinetic renders. The delivery check asks for the actual decision."""
    if not transcript or not Path(transcript).is_file():
        return []
    from checks import load_words  # The delivery checks also consume spoken_exchanges.
    try:
        words = load_words(transcript)
    except (OSError, ValueError, OverflowError) as error:
        return [{"code": EXCHANGE_CODE, "time": 0,
                 "advice": f"No pude ubicar los intercambios ({type(error).__name__}). Revisá la transcripción."}]
    return [{"code": EXCHANGE_CODE, "time": cue.at, "advice": cue.question} for cue in spoken_exchanges(words)]
