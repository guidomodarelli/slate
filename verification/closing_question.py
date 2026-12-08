"""El cierre de un guion según su pedido: lo que se le pide a quien mira al final (pedido de Guido, 07/12/2026).

Cada guion tiene tres decisiones separadas: `intencion` (qué le hace el video a quien mira), `forma` (cómo se arma) y
`pedido` ({"tipo", "palabra", "que"}: lo que se le pide al final). El pedido decide el cierre: con `pregunta` el cierre
es una pregunta abierta sobre el tema, para que quien mira comente (pedido de Guido, 28/11/2026: «preguntas abiertas
que tengan relación con lo que se está hablando, para dar pie a la comunidad»); con `comenta` es una palabra clave que
se dice en el cierre; con `ninguno` no hace falta cierre ni se exige pregunta.

En Reloop el cierre es el campo «cierre» del guion: la página Guiones lo muestra al final, lo cuenta en la duración y
lo lee en «Leer mientras grabo». Lo revisa el hook de los guiones (script_hook.py, con review_script), antes de que
«preproduction.py save» los mande a Reloop. El verificador de reels (checks.verify_reel) solo tiene la transcripción,
no el guion: sobre lo último que se dice avisa, sin dar por malo un cierre que no es pregunta. Que el cierre tenga que
ver con el tema no se puede medir: eso lo cuida la regla (skill-rules/preproduccion.md).
"""
import re

from results import ERROR, OK, WARNING, CheckResult

CLOSING_KEY = "cierre"                 # el campo del guion en Reloop (tools/preproduction.py, reloop/web/public/_worker.js)
CLOSING_TEXT_KEY = "texto"             # the closing text when the closing comes as an object with its shots
CHECK_NAME = "Pregunta final"
# Las tres decisiones de un guion (campos de guion.json, en castellano como los demás de Guiones): qué le hace el video a
# quien mira, cómo se arma y qué se le pide al final. Las claves son lo que se guarda; el valor, cómo se lee en pantalla.
INTENTIONS = {"educar": "Educar", "inspirar": "Inspirar", "entretener": "Entretener", "vender": "Vender"}
FORMATS = {"pasos": "Paso a paso", "lista": "Lista", "demo": "Demostración", "comparacion": "Comparación",
           "mito": "Mito o verdad", "error": "Error común", "objecion": "Responder una objeción", "oferta": "Oferta",
           "caso": "Caso real", "antes_despues": "Antes y después", "historia": "Historia",
           "comentario": "Respondo un comentario", "sketch": "Sketch", "reto": "Reto",
           "diario": "Día X de…", "error_propio": "Mi error más grande", "dia_en_mi_vida": "Un día en mi vida",
           "aprendizajes": "Lo que aprendí", "expectativa_realidad": "Expectativa vs. realidad",
           "haria_diferente": "Qué haría diferente", "tip": "Tip rápido", "que_hago": "Qué hago"}
REQUEST_TYPES = {"pregunta": "Pregunta para comentar", "guardar": "Que lo guarde", "compartir": "Que lo mande",
                 "comenta": "Que comente una palabra clave", "mensaje": "Que escriba por privado",
                 "seguime": "Que siga la cuenta", "enlace": "Que entre al link", "ninguno": "Sin pedido"}
MIN_WORDS, MAX_WORDS = 6, 25           # los mismos que avisa preproduction.py (CIERRE_MIN, CIERRE_MAX)
SPOKEN_ENDING_SENTENCES = 2            # en el reel, la pregunta tiene que estar en las dos últimas oraciones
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
    problems = []
    count = len(words_of(text))
    if not MIN_WORDS <= count <= MAX_WORDS:
        problems.append((WARNING, f"la pregunta final tiene {count} palabras: que tenga de {MIN_WORDS} a {MAX_WORDS}"))
    if not is_open(text):
        problems.append((WARNING, f"«{text[:PREVIEW_CHARACTERS]}» se contesta con sí o no: sumale una pregunta abierta "
                                  f"(«¿Qué…?», «¿Cuál…?», «¿Cómo…?») o «contame en los comentarios»"))
    return problems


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
    """El motivo si el campo falta o su valor no está en la lista; None si está bien."""
    value = script.get(key)
    if value in (None, ""):
        return f"falta «{key}»: va uno de {_listed(allowed)}"
    if not isinstance(value, str) or value not in allowed:
        return f"«{key}» trae «{value}»: tiene que ser uno de {_listed(allowed)}"
    return None


def _review_request(script):
    """El pedido del guion: ([motivos], tipo o None, palabra, qué se manda)."""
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
    """Los motivos para frenar el cierre según el pedido."""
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
    """Los motivos para frenar un guion: sin intención, forma o pedido (o con valores fuera de la lista) o con un cierre
    que no cumple su pedido. Lista vacía si está bien. Levanta ValueError si el cierre no es texto (closing_of_script)."""
    if not isinstance(script, dict):
        raise ValueError("closing_question.review_script: el guion tiene que ser un objeto JSON")
    problems = [reason for reason in (_review_choice(script, INTENTION_KEY, INTENTIONS),
                                      _review_choice(script, FORMAT_KEY, FORMATS)) if reason]
    request_problems, kind, keyword, gives = _review_request(script)
    problems += request_problems
    closing = closing_of_script(script)
    if kind:
        problems += _review_closing_for(kind, keyword, gives, closing)
    return problems


def spoken_ending(words, sentences=SPOKEN_ENDING_SENTENCES):
    """Las últimas oraciones que se dicen en el reel, armadas con las palabras de su transcripción (Word.text)."""
    text = " ".join(word.text for word in words).strip()
    found = [sentence.strip() for sentence in SENTENCE_PATTERN.findall(text) if sentence.strip()]
    return " ".join(found[-sentences:])


def check_closing_question(words):
    """Qué cierra el reel. Es un aviso, no un error: el reel no conoce su guion (solo tiene la transcripción) y no
    sabe qué pedido hizo (pregunta, palabra clave, guardar, sin pedido), así que un final sin pregunta no es malo por sí
    solo. Si el guion pidió una pregunta, el cierre tiene que serlo; el transcriptor a veces no pone el «?» (si la
    pregunta se escucha, revisalo a ojo)."""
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
