"""Las palabras del crudo y las del corte.

- Lee la transcripción precisa del crudo (`transcription/transcribe.py`): exige «conf», porque la del kit inventa el fin
  de cada palabra y con ella un corte «con aire» igual se come una «-sión» (v2 de EXEN6302).
- Arma la transcripción del corte recalculando los tiempos de la del crudo (T6): no se vuelve a transcribir, así los
  subtítulos son los del borrador aprobado.
"""
import json
from dataclasses import dataclass

import cutting_paths  # noqa: F401
from cut_settings import TIME_DECIMALS  # noqa: E402
from reel_contracts import WORD_CONFIDENCE_KEY, WORD_END_KEY, WORD_START_KEY, WORD_TEXT_KEY, WORDS_SUFFIX  # noqa: E402

PREVIEW_CHARACTERS = 80
EDGE_EPSILON_SECONDS = 1e-6


class TranscriptionError(ValueError):
    """La transcripción del crudo no sirve para cortar: el mensaje dice qué hacer."""


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    confidence: float


def load_precise_words(path):
    """Las palabras de la transcripción precisa del crudo. TranscriptionError si no es una lista de palabras con
    tiempos o si no es la precisa (sin «conf»)."""
    try:
        with open(path, encoding="utf-8") as words_file:
            items = json.load(words_file)
    except (OSError, json.JSONDecodeError) as error:
        raise TranscriptionError(f"no pude leer la transcripción «{path}»: {error}") from error
    if not isinstance(items, list) or not items:
        raise TranscriptionError(f"«{path}» tiene que ser la lista de palabras de transcription/transcribe.py")
    words = []
    for index, item in enumerate(items):
        try:
            text, start, end = str(item[WORD_TEXT_KEY]), float(item[WORD_START_KEY]), float(item[WORD_END_KEY])
        except (KeyError, TypeError, ValueError) as error:
            raise TranscriptionError(f"la palabra {index} de «{path}» no tiene «{WORD_TEXT_KEY}», «{WORD_START_KEY}» y "
                                     f"«{WORD_END_KEY}» ({str(item)[:PREVIEW_CHARACTERS]})") from error
        if WORD_CONFIDENCE_KEY not in item:
            raise TranscriptionError(
                f"«{path}» no es la transcripción precisa (sus palabras no traen «{WORD_CONFIDENCE_KEY}»): la del kit "
                "inventa el fin de cada palabra y un corte con aire igual se la puede comer. Transcribí el crudo con "
                f"transcription/transcribe.py y pasá ese {WORDS_SUFFIX}")
        words.append(Word(text, start, end, float(item[WORD_CONFIDENCE_KEY])))
    return words


def segment_offsets(segments):
    """Dónde empieza cada tramo en el corte (segundos): la suma de los anteriores."""
    offsets, total = [], 0.0
    for start, end in segments:
        offsets.append(total)
        total += end - start
    return offsets


def remap_words(words, segments):
    """Las palabras de cada tramo con los tiempos del corte, en el orden de los tramos (un tramo repetido, como un
    cold open, repite sus palabras). Una palabra entra si su mitad cae adentro del tramo; los bordes se recortan al
    tramo (con cortes por texto no pasa: nunca cortan una palabra)."""
    remapped = []
    for (start, end), offset in zip(segments, segment_offsets(segments)):
        for word in words:
            middle = (word.start + word.end) / 2
            if start - EDGE_EPSILON_SECONDS <= middle <= end + EDGE_EPSILON_SECONDS:
                new_start = offset + max(word.start, start) - start
                new_end = offset + min(word.end, end) - start
                remapped.append(Word(word.text, new_start, new_end, word.confidence))
    return remapped


def to_json_items(words):
    """Misma forma que el .words.json de la transcripción precisa: {word, start, end, conf}."""
    return [{WORD_TEXT_KEY: word.text, WORD_START_KEY: round(word.start, TIME_DECIMALS),
             WORD_END_KEY: round(word.end, TIME_DECIMALS), WORD_CONFIDENCE_KEY: word.confidence} for word in words]


def plain_text(words):
    return " ".join(word.text for word in words)
