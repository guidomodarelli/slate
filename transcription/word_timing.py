"""De los pedazos que devuelve el modelo a palabras con su inicio y su fin de verdad.

Parakeet devuelve pedazos de palabra («▁prof», «esi», «ón», «.») con el momento en que empiezan, cuánto duran y qué
tan seguro está de cada uno. Acá se juntan en palabras y se ajustan los tiempos con la voz medida en el audio:

- **Fin:** donde la voz se apaga después del último pedazo de la palabra. El kit ponía el inicio de la palabra
  siguiente o, antes de una pausa, 0,30 s fijos: «profesión.» terminaba en 35,38 s y la voz sigue hasta 35,59 s.
- **Inicio:** si en el inicio que da el modelo todavía no suena la voz (pasa después de una pausa: el modelo suele
  adelantarse hasta 0,4 s), el inicio se corre hasta donde arranca la voz, con un poco de aire.
- **Palabras enteras en el silencio:** a veces el modelo pone toda la primera palabra (o dos) antes de que arranque la
  voz, y la voz recién empieza en la palabra siguiente («No importa» en EXEN6302: «No» de 25,80 a 26,12 s y la voz a
  las 26,06). Esas palabras se corren hasta la voz y se reparten el tramo con la siguiente, según cuántas letras tiene
  cada una.
- **Confianza:** la más baja de los pedazos con letras (la puntuación no cuenta).
"""
import math
from dataclasses import dataclass, replace

import repo_paths  # noqa: F401  (deja importable verification/, donde está la forma del .words.json)
from reel_contracts import WORD_CONFIDENCE_KEY, WORD_END_KEY, WORD_START_KEY, WORD_TEXT_KEY  # noqa: E402

WORD_START_MARKERS = ("▁", " ")
TIME_EPSILON = 1e-9                 # para que dos tiempos iguales no dependan del redondeo
PUNCTUATION_CHARACTERS = set(".,;:!?¿¡…\"'«»()[]-–—")
OPENING_PUNCTUATION = set("¿¡«\"'([")


@dataclass(frozen=True)
class Piece:
    """Un pedazo de palabra como lo devuelve el modelo, con tiempos en segundos del tramo."""
    text: str
    start: float
    duration: float
    log_probability: float


@dataclass(frozen=True)
class TranscribedWord:
    """Una palabra con tiempos en segundos del archivo.

    last_piece_start y model_end son los del modelo (el inicio del último pedazo con letras y su fin): sirven para
    ajustar el fin con la voz."""
    text: str
    start: float
    end: float
    confidence: float
    last_piece_start: float
    model_end: float


def is_punctuation(text):
    stripped = text.strip()
    return bool(stripped) and all(character in PUNCTUATION_CHARACTERS for character in stripped)


def assemble_words(pieces, offset_seconds):
    """Junta los pedazos de un tramo en palabras. offset_seconds: dónde empieza el tramo en el archivo."""
    drafts = []
    for piece in pieces:
        text = piece.text.lstrip("".join(WORD_START_MARKERS))
        if not text:
            continue
        starts_word = piece.text[:1] in WORD_START_MARKERS or not drafts
        start = offset_seconds + piece.start
        if starts_word:
            drafts.append({"text": text, "start": start, "confidence": 1.0, "last_piece_start": None, "model_end": None})
        else:
            drafts[-1]["text"] += text
        if not is_punctuation(text):
            draft = drafts[-1]
            draft["confidence"] = min(draft["confidence"], math.exp(piece.log_probability))
            draft["last_piece_start"] = start
            draft["model_end"] = start + piece.duration
    return _attach_loose_punctuation(drafts)


def _attach_loose_punctuation(drafts):
    """Un signo suelto («¿» o «.» como palabra aparte) se pega a la palabra que corresponde."""
    words = []
    pending_prefix = ""
    for draft in drafts:
        if draft["last_piece_start"] is None:   # solo puntuación
            if set(draft["text"]) <= OPENING_PUNCTUATION:
                pending_prefix += draft["text"]
            elif words:
                words[-1] = replace(words[-1], text=words[-1].text + draft["text"])
            continue
        words.append(TranscribedWord(pending_prefix + draft["text"], draft["start"], draft["model_end"],
                                     draft["confidence"], draft["last_piece_start"], draft["model_end"]))
        pending_prefix = ""
    return words


def close_short_gaps(voiced, max_gap_windows):
    """Rellena los huecos sin voz de hasta max_gap_windows ventanas que quedan entre dos ventanas con voz."""
    filled = list(bool(value) for value in voiced)
    index = 0
    total = len(filled)
    while index < total:
        if filled[index]:
            index += 1
            continue
        first = index
        while index < total and not filled[index]:
            index += 1
        if 0 < first and index < total and index - first <= max_gap_windows:
            filled[first:index] = [True] * (index - first)
    return filled


def drop_short_runs(voiced, min_run_windows):
    """Saca los ratitos de «voz» más cortos que min_run_windows ventanas: un chasquido de labios o un roce no son
    una palabra (en EXEN6302, un chasquido de 20 ms antes de «¿Te» cortaba esa palabra a la mitad)."""
    solid = list(voiced)
    index = 0
    total = len(solid)
    while index < total:
        if not solid[index]:
            index += 1
            continue
        first = index
        while index < total and solid[index]:
            index += 1
        if index - first < min_run_windows:
            solid[first:index] = [False] * (index - first)
    return solid


@dataclass(frozen=True)
class VoiceTiming:
    """Parameters of the voice adjustment (in seconds), so the tests do not depend on global constants.

    max_early_shift and max_early_words: how far a word the model put entirely in the silence before the voice is
    moved (0 turns that adjustment off). min_shared_word: the shortest each shifted word may last when they do not all
    fit with min_word (0: they are not shrunk)."""
    window_seconds: float
    max_end_extension: float
    max_onset_delay: float
    min_onset_run: float
    onset_lead: float
    min_word: float
    max_early_shift: float = 0.0
    max_early_words: int = 0
    min_shared_word: float = 0.0


def _window(seconds, timing):
    return int(math.floor(seconds / timing.window_seconds + 1e-9))


def _refined_start(word, next_model_start, voiced, timing):
    first = _window(word.start, timing)
    if first >= len(voiced) or voiced[first]:
        return word.start
    latest = min(word.start + timing.max_onset_delay, word.model_end - timing.min_word, next_model_start - timing.min_word)
    for index in range(first, min(_window(latest, timing), len(voiced) - 1) + 1):
        if voiced[index]:
            return max(word.start, index * timing.window_seconds - timing.onset_lead)
    return word.start


def _refined_end(word, start, next_start, voiced, timing):
    limit = min(next_start, word.model_end + timing.max_end_extension)
    if limit - start <= timing.min_word:
        return limit
    last_piece = _window(word.last_piece_start, timing)
    last_voiced = None
    for index in range(_window(start, timing), min(_window(limit, timing), len(voiced))):
        if voiced[index]:
            last_voiced = index
        elif index >= last_piece and last_voiced is not None:
            break
    end = (last_voiced + 1) * timing.window_seconds if last_voiced is not None else word.model_end
    return min(max(end, start + timing.min_word), limit)


def _first_voiced(voiced, first_window, after_last_window):
    for index in range(max(0, first_window), min(after_last_window, len(voiced))):
        if voiced[index]:
            return index
    return None


def _voice_run_end(voiced, first_window, timing):
    """Dónde se apaga la voz que suena desde first_window (en segundos)."""
    index = first_window
    while index < len(voiced) and voiced[index]:
        index += 1
    return index * timing.window_seconds


def _letters(text):
    """Cuántas letras (o números) tiene la palabra: con eso se reparte el tramo entre las palabras corridas."""
    return max(1, sum(character.isalnum() for character in text))


def _split_by_letters(words, span_start, span_end, min_word):
    """Los inicios de words repartiendo [span_start, span_end): cada una tiene al menos min_word y lo que sobra se
    reparte según las letras de cada una. El tramo tiene que alcanzar para min_word por palabra."""
    weights = [_letters(word.text) for word in words]
    spare = span_end - span_start - min_word * len(words)
    starts, start = [], span_start
    for weight in weights:
        starts.append(start)
        start += min_word + spare * weight / sum(weights)
    return starts


def _is_before_the_voice(words, index, onset, timing):
    """¿La voz arranca recién cuando ya terminó words[index] (según el modelo)? Cuenta como terminada si le quedan
    menos de min_word de voz, o de la mitad de lo que dura si es más corta: una palabra de 80 ms con voz en su
    segunda mitad sí tiene su voz."""
    word = words[index]
    next_model_start = words[index + 1].start if index + 1 < len(words) else math.inf
    own_end = min(word.model_end, next_model_start)
    return own_end - onset < min(timing.min_word, (own_end - word.start) / 2) - TIME_EPSILON


def _early_run(words, starts, index, voiced, timing):
    """Si el modelo puso words[index] entera antes de que arranque la voz, (ventana, ancla): la ventana en que arranca
    la voz y la primera palabra siguiente que sí tiene voz adentro. Si no, None."""
    word = words[index]
    first = _window(starts[index], timing)
    if first < len(voiced) and voiced[first]:
        return None              # la voz ya suena donde empieza la palabra
    onset_window = _first_voiced(voiced, first, _window(word.start + timing.max_early_shift, timing) + 1)
    if onset_window is None:
        return None
    onset = onset_window * timing.window_seconds
    if not _is_before_the_voice(words, index, onset, timing):
        return None              # la voz arranca adentro de la palabra: es suya
    anchor = index + 1
    while anchor < len(words) and _is_before_the_voice(words, anchor, onset, timing):
        anchor += 1              # esta también quedó entera antes de la voz
    if anchor >= len(words) or anchor - index > timing.max_early_words:
        return None
    return onset_window, anchor


def _realign_early_words(words, starts, voiced, timing):
    """Corre hasta la voz las palabras que el modelo puso enteras en el silencio de antes (Q3).

    La primera palabra que sí tiene voz adentro es el ancla. Si el ancla ya empieza bien después de que arranca la
    voz, las palabras corridas se reparten la voz que arranca ahí, hasta que se apaga o hasta el ancla (si después
    viene una pausa, la última no se estira por el silencio); si no, el ancla entra en el reparto hasta donde se
    apaga su voz. Devuelve los inicios nuevos y el fin de cada palabra corrida."""
    starts = list(starts)
    fixed_ends = {}
    index = 0
    while index < len(words):
        found = _early_run(words, starts, index, voiced, timing) if timing.max_early_words else None
        if found is None:
            index += 1
            continue
        onset_window, anchor = found
        span_start = max(starts[index], onset_window * timing.window_seconds - timing.onset_lead)
        early = words[index:anchor]
        if starts[anchor] - span_start >= timing.min_word * (len(early) + 1):
            voice_end = max(_voice_run_end(voiced, onset_window, timing), span_start + timing.min_word * len(early))
            shared, span_end = early, min(starts[anchor], voice_end)
        else:
            # hasta donde se apaga la voz del ancla, no hasta su fin del modelo: si su último pedazo se come la pausa
            # que sigue, el reparto la empujaría al silencio
            next_start = starts[anchor + 1] if anchor + 1 < len(words) else math.inf
            shared = words[index:anchor + 1]
            span_end = _refined_end(words[anchor], starts[anchor], next_start, voiced, timing)
        min_word = timing.min_word
        if span_end - span_start < min_word * len(shared) - TIME_EPSILON:
            # Two short words said fast («¿Qué le» in IMG_5086: 0.14 s of voice) fit if each one gets at least
            # min_shared_word: the model's 80 ms frames are longer than a real «le»
            min_word = max(timing.min_shared_word or timing.min_word, (span_end - span_start) / len(shared))
            if min_word > timing.min_word or span_end - span_start < min_word * len(shared) - TIME_EPSILON:
                index = anchor
                continue             # there is no room for all of them: better keep what the model gave
        shared_starts = _split_by_letters(shared, span_start, span_end, min_word)
        for offset, start in enumerate(shared_starts):
            starts[index + offset] = start
        for offset in range(len(early)):
            # cada palabra corrida termina donde empieza la siguiente; la última sin ancla, donde se apaga su voz
            fixed_ends[index + offset] = shared_starts[offset + 1] if offset + 1 < len(shared) else span_end
        index = anchor
    return starts, fixed_ends


def refine_with_voice(words, voiced, timing):
    """Ajusta inicio y fin de cada palabra con la voz por ventana (voiced, con los huecos cortos ya rellenos)."""
    voiced = drop_short_runs(voiced, max(1, int(round(timing.min_onset_run / timing.window_seconds))))
    model_starts = [word.start for word in words] + [math.inf]
    starts = [_refined_start(word, model_starts[index + 1], voiced, timing) for index, word in enumerate(words)]
    starts, fixed_ends = _realign_early_words(words, starts, voiced, timing)
    starts.append(math.inf)
    refined = []
    for index, word in enumerate(words):
        end = fixed_ends.get(index)
        if end is None:
            end = _refined_end(word, starts[index], starts[index + 1], voiced, timing)
        refined.append(replace(word, start=starts[index], end=end))
    return refined


def to_json_items(words, time_decimals, confidence_decimals):
    """Forma del .words.json del kit ({word, start, end}) más «conf», la confianza de la palabra (las claves son las de
    verification/reel_contracts.py)."""
    return [{WORD_TEXT_KEY: word.text, WORD_START_KEY: round(word.start, time_decimals),
             WORD_END_KEY: round(word.end, time_decimals), WORD_CONFIDENCE_KEY: round(word.confidence, confidence_decimals)}
            for word in words]
