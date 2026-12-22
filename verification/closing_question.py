"""The closing of a script, decided by its request: what the viewer is asked to do at the end (Guido, 2026-12-07).

Each script carries three separate decisions: `intencion` (what the video does to the viewer), `forma` (how it is built)
and `pedido` ({"tipo", "palabra", "que"}: what is asked at the end). The request decides the closing: with `pregunta` it
is an open question about the topic, so people comment (Guido, 2026-11-28); with `comenta` it says the keyword to
comment; with `ninguno` no closing and no question are required.

In Reloop the closing is the `cierre` field: the Guiones page shows it at the end, counts it in the duration and reads
it in «Leer mientras grabo». The scripts hook (script_hook.py, with review_script) checks it before
«preproduction.py save» sends the script to Reloop. The reel verifier (checks.verify_reel) only has the transcript, not
the script: it warns about the last thing said, without calling a closing that is not a question wrong. Whether the
closing fits the topic cannot be measured: the rule covers that (skill-rules/preproduccion.md).
"""
import re

from results import ERROR, OK, WARNING, CheckResult

CLOSING_KEY = "cierre"                 # el campo del guion en Reloop (tools/preproduction.py, reloop/web/public/_worker.js)
POST_TEXT_KEY = "descripcion"          # the text of the post: where a reel without voice makes its request
SHORT_TEXT_FORMAT = "texto_corto"
CLOSING_TEXT_KEY = "texto"             # the closing text when the closing comes as an object with its shots
CHECK_NAME = "Pregunta final"
# The three decisions of a script (guion.json fields, in Spanish like the rest of Guiones): what the video does to the
# viewer, how it is built and what it asks at the end. The keys are what is stored; the values, what the person reads.
INTENTIONS = {"educar": "Educar", "inspirar": "Inspirar", "entretener": "Entretener", "vender": "Vender"}
FORMATS = {"pasos": "Paso a paso", "lista": "Lista", "demo": "Demostración", "comparacion": "Comparación",
           "mito": "Mito o verdad", "error": "Error común", "objecion": "Responder una objeción", "oferta": "Oferta",
           "caso": "Caso real", "antes_despues": "Antes y después", "historia": "Historia",
           "comentario": "Respondo un comentario", "sketch": "Sketch", "reto": "Reto",
           "diario": "Día X de…", "error_propio": "Mi error más grande", "dia_en_mi_vida": "Un día en mi vida",
           "aprendizajes": "Lo que aprendí", "expectativa_realidad": "Expectativa vs. realidad",
           "haria_diferente": "Qué haría diferente", "tip": "Tip rápido", "que_hago": "Qué hago",
           "texto_corto": "Texto corto sin voz"}
REQUEST_TYPES = {"pregunta": "Pregunta para comentar", "guardar": "Que lo guarde", "compartir": "Que lo mande",
                 "comenta": "Que comente una palabra clave", "mensaje": "Que escriba por privado",
                 "seguime": "Que siga la cuenta", "enlace": "Que entre al link", "ninguno": "Sin pedido"}
SPOKEN_ENDING_SENTENCES = 2            # Transcript context for the reel check, independent of the script's length.
# Lo que hace abierta a una pregunta: una palabra interrogativa (con tilde: «que» sin tilde no pregunta) o una
# invitación a contar en los comentarios. «¿Te pasó?» sola se contesta con sí o no.
OPEN_QUESTION_WORDS = ("qué", "cuál", "cuáles", "cómo", "cuánto", "cuánta", "cuántos", "cuántas", "dónde", "cuándo",
                       "quién", "quiénes")
INVITATION_WORDS = ("contame", "contanos", "comentá", "comentame", "comentalo", "comentarios", "dejame", "dejalo",
                    "escribime", "decime", "respondeme")
TAG_PATTERN = re.compile(r"<[^>]+>|&[a-z#0-9]+;")
WORD_PATTERN = re.compile(r"\w+", re.UNICODE)
SENTENCE_PATTERN = re.compile(r"[^.!?…]*[.!?…]+|[^.!?…]+$")
QUESTION_MARK = "?"
PREVIEW_CHARACTERS = 120
RULE_HINT = "Regla: skill-rules/preproduccion.md, «Pregunta final»."
INTENTION_KEY, FORMAT_KEY, REQUEST_KEY = "intencion", "forma", "pedido"
REQUEST_TYPE_KEY, REQUEST_KEYWORD_KEY, REQUEST_GIVES_KEY = "tipo", "palabra", "que"
QUESTION_REQUEST, KEYWORD_REQUEST, MESSAGE_REQUEST, NO_REQUEST = "pregunta", "comenta", "mensaje", "ninguno"


def plain_text(text):
    """El texto sin las marcas de la palabra resaltada (<em>) ni entidades HTML, con los espacios normalizados."""
    return " ".join(TAG_PATTERN.sub(" ", str(text or "")).split())


def words_of(text):
    """Las palabras del texto, en minúsculas."""
    return [word.lower() for word in WORD_PATTERN.findall(plain_text(text))]


def is_open(text):
    """¿La pregunta invita a contar algo? Una palabra interrogativa o una invitación a comentar alcanzan."""
    words = set(words_of(text))
    return bool(words & set(OPEN_QUESTION_WORDS)) or bool(words & set(INVITATION_WORDS))


def review_closing(text):
    """Los problemas de una pregunta final: [(estado, motivo)], con ERROR si falta o no es una pregunta."""
    text = plain_text(text)
    if not text:
        return [(ERROR, f"falta la pregunta final («{CLOSING_KEY}»): una pregunta abierta sobre el tema, para que "
                        f"quien mira comente (por ejemplo «¿Y a vos qué te pasó? Contame en los comentarios»)")]
    if QUESTION_MARK not in text:
        return [(ERROR, f"la pregunta final («{text[:PREVIEW_CHARACTERS]}») no es una pregunta: le falta «?»")]
    if not is_open(text):
        return [(WARNING, f"«{text[:PREVIEW_CHARACTERS]}» se contesta con sí o no. Probá con una pregunta abierta "
                          f"(«¿Qué…?», «¿Cuál…?», «¿Cómo…?») o sumá «contame en los comentarios».")]
    return []


def closing_of_script(script):
    """La pregunta final de un guion (el JSON que se guarda en Reloop, simple o completo).

    The closing comes as a string or, since 2026-11-30, as an object with its text and shots
    (`{"texto": "¿…?", "tomas": [...]}`), the same way tools/preproduction.py accepts it (text_and_shots). Returns the
    text ("" when there is no closing) and raises ValueError when the field or its text is not a string.
    """
    if not isinstance(script, dict):
        raise ValueError("closing_question.closing_of_script: el guion tiene que ser un objeto JSON")
    value = script.get(CLOSING_KEY)
    if isinstance(value, dict):
        text = value.get(CLOSING_TEXT_KEY)
        if text is not None and not isinstance(text, str):
            raise ValueError(f"closing_question.closing_of_script: «{CLOSING_KEY}.{CLOSING_TEXT_KEY}» tiene que ser "
                             f"un texto (vino {type(text).__name__})")
        return text or ""
    if value is not None and not isinstance(value, str):
        raise ValueError(f"closing_question.closing_of_script: «{CLOSING_KEY}» tiene que ser un texto o un objeto "
                         f"con «{CLOSING_TEXT_KEY}» (vino {type(value).__name__})")
    return value or ""


def _listed(values):
    return ", ".join(values)


def _review_choice(script, key, allowed):
    """Why the field is wrong (missing or off its list), or None when it is fine."""
    value = script.get(key)
    if value in (None, ""):
        return f"falta «{key}»: va uno de {_listed(allowed)}"
    if not isinstance(value, str) or value not in allowed:
        return f"«{key}» trae «{value}»: tiene que ser uno de {_listed(allowed)}"
    return None


def _review_request(script):
    """The request of the script: ([problems], type or None, keyword, what is sent)."""
    request = script.get(REQUEST_KEY)
    if request is None:
        return [f"falta «{REQUEST_KEY}»: un objeto con «{REQUEST_TYPE_KEY}» (uno de {_listed(REQUEST_TYPES)}) y, con "
                f"«{KEYWORD_REQUEST}», «{REQUEST_KEYWORD_KEY}» y «{REQUEST_GIVES_KEY}»"], None, "", ""
    if not isinstance(request, dict):
        return [f"«{REQUEST_KEY}» tiene que ser un objeto con «{REQUEST_TYPE_KEY}» (uno de {_listed(REQUEST_TYPES)}), "
                f"no {type(request).__name__}"], None, "", ""
    kind = request.get(REQUEST_TYPE_KEY)
    if kind in (None, ""):
        return [f"falta «{REQUEST_KEY}.{REQUEST_TYPE_KEY}»: va uno de {_listed(REQUEST_TYPES)}"], None, "", ""
    if not isinstance(kind, str) or kind not in REQUEST_TYPES:
        return [f"«{REQUEST_KEY}.{REQUEST_TYPE_KEY}» trae «{kind}»: tiene que ser uno de {_listed(REQUEST_TYPES)}"], \
            None, "", ""
    keyword, gives = plain_text(request.get(REQUEST_KEYWORD_KEY)), plain_text(request.get(REQUEST_GIVES_KEY))
    return [], kind, keyword, gives


def _review_closing_for(kind, keyword, gives, closing):
    """The reasons to block the closing, given the request."""
    if kind == QUESTION_REQUEST:
        return [reason for status, reason in review_closing(closing) if status == ERROR]
    problems = []
    if kind == KEYWORD_REQUEST:
        if not keyword:
            problems.append(f"falta «{REQUEST_KEY}.{REQUEST_KEYWORD_KEY}»: la palabra que quien mira comenta (por "
                            f"ejemplo «PRECIO»)")
        if not gives:
            problems.append(f"falta «{REQUEST_KEY}.{REQUEST_GIVES_KEY}»: lo real que se manda a quien la comenta")
    if kind != NO_REQUEST and not plain_text(closing):
        problems.append(f"falta el cierre («{CLOSING_KEY}»): el pedido «{kind}» ({REQUEST_TYPES[kind]}) se dice en la "
                        f"última frase del guion")
    elif keyword and kind in (KEYWORD_REQUEST, MESSAGE_REQUEST) and not set(words_of(keyword)) <= set(words_of(closing)):
        problems.append(f"el cierre no dice la palabra «{keyword}» del pedido: quien mira tiene que oírla para "
                        f"escribirla")
    return problems


def review_script(script):
    """The reasons to block a script: intention, format or request missing or off their lists, or a closing that does
    not fulfil its request. Empty when it is fine. Raises ValueError when the closing is not text (closing_of_script)."""
    if not isinstance(script, dict):
        raise ValueError("closing_question.review_script: el guion tiene que ser un objeto JSON")
    problems = [reason for reason in (_review_choice(script, INTENTION_KEY, INTENTIONS),
                                      _review_choice(script, FORMAT_KEY, FORMATS)) if reason]
    request_problems, kind, keyword, gives = _review_request(script)
    problems += request_problems
    closing = closing_of_script(script)
    silent = script.get(FORMAT_KEY) == SHORT_TEXT_FORMAT
    if silent:
        closing = f"{closing}\n{script.get(POST_TEXT_KEY) or ''}"
    if kind:
        reasons = _review_closing_for(kind, keyword, gives, closing)
        if reasons and silent:
            reasons.append(f"en un texto corto sin voz el pedido va en «{POST_TEXT_KEY}», el texto de la publicación")
        problems += reasons
    return problems


def spoken_ending(words, sentences=SPOKEN_ENDING_SENTENCES):
    """Las últimas oraciones que se dicen en el reel, armadas con las palabras de su transcripción (Word.text)."""
    text = " ".join(word.text for word in words).strip()
    found = [sentence.strip() for sentence in SENTENCE_PATTERN.findall(text) if sentence.strip()]
    return " ".join(found[-sentences:])


def check_closing_question(words):
    """How the reel closes. A warning, never an error: the reel does not know its script (only the transcript), so it
    cannot tell which request it had, and an ending without a question is not wrong by itself. The transcriber
    sometimes misses the «?», so a question that is heard is checked by eye."""
    if not words:
        return CheckResult(CHECK_NAME, WARNING, "no hay transcripción del reel: no pude revisar cómo cierra")
    ending = spoken_ending(words)
    preview = ending[-PREVIEW_CHARACTERS:]
    if QUESTION_MARK not in ending:
        return CheckResult(CHECK_NAME, WARNING, f"el reel no termina en una pregunta (lo último que se dice: «{preview}»). "
                                                f"Está bien si el pedido del guion es otro (una palabra clave, guardar, "
                                                f"mandarlo, un enlace) o no hay pedido: compará con el «pedido» del guion "
                                                f"y, si era una pregunta y se escucha sin «?» en la transcripción, "
                                                f"revisalo a ojo. {RULE_HINT}")
    if not is_open(ending):
        return CheckResult(CHECK_NAME, WARNING, f"cierra con una pregunta de sí o no («{preview}»): si el pedido del guion "
                                                f"es una pregunta, conviene una abierta o «contame en los comentarios». "
                                                f"{RULE_HINT}")
    return CheckResult(CHECK_NAME, OK, f"cierra con una pregunta para los comentarios: «{preview}»")
