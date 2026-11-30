"""La pregunta final (el call to action): cada guion y cada reel cierran con una pregunta abierta sobre el tema, para
que quien mira comente (pedido de Guido, 28/11/2026: «preguntas abiertas que tengan relación con lo que se está
hablando, para dar pie a la comunidad»).

En Reloop la pregunta final es el campo «cierre» del guion: la página Guiones la muestra al final, la cuenta en la
duración y la lee en «Leer mientras grabo». La revisan el hook de los guiones (script_hook.py), antes de que
«preproduction.py save» los mande a Reloop, y el verificador de reels (checks.verify_reel), sobre lo último que se
dice en el video. Que la pregunta tenga que ver con el tema no se puede medir: eso lo cuida la regla
(skill-rules/preproduccion.md).
"""
import re

from results import ERROR, OK, WARNING, CheckResult

CLOSING_KEY = "cierre"                 # el campo del guion en Reloop (tools/preproduction.py, reloop/web/public/_worker.js)
CLOSING_TEXT_KEY = "texto"             # the closing text when the closing comes as an object with its shots
CHECK_NAME = "Pregunta final"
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


def spoken_ending(words, sentences=SPOKEN_ENDING_SENTENCES):
    """Las últimas oraciones que se dicen en el reel, armadas con las palabras de su transcripción (Word.text)."""
    text = " ".join(word.text for word in words).strip()
    found = [sentence.strip() for sentence in SENTENCE_PATTERN.findall(text) if sentence.strip()]
    return " ".join(found[-sentences:])


def check_closing_question(words):
    """Que el reel cierre con la pregunta final. Es un aviso, no un error: los reels anteriores no la tienen y el
    transcriptor a veces no pone el «?» (si la pregunta se escucha, revisalo a ojo)."""
    if not words:
        return CheckResult(CHECK_NAME, WARNING, "no hay transcripción del reel: no pude revisar que cierre con una pregunta")
    ending = spoken_ending(words)
    preview = ending[-PREVIEW_CHARACTERS:]
    if QUESTION_MARK not in ending:
        return CheckResult(CHECK_NAME, WARNING, f"el reel no cierra con una pregunta para los comentarios (lo último que "
                                                f"se dice: «{preview}»). {RULE_HINT} Si la pregunta se escucha y el "
                                                f"transcriptor no puso «?», revisalo a ojo")
    if not is_open(ending):
        return CheckResult(CHECK_NAME, WARNING, f"cierra con una pregunta de sí o no («{preview}»): conviene una abierta "
                                                f"o «contame en los comentarios». {RULE_HINT}")
    return CheckResult(CHECK_NAME, OK, f"cierra con una pregunta para los comentarios: «{preview}»")
