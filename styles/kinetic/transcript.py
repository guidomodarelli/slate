"""Las palabras del video por texto, no por número, y los cortes leídos de la lista de cortes.

Un plan que dice «la palabra 34» se rompe en silencio cuando la transcripción cambia: un «eh» nuevo al principio corre
todas las demás y el reel muestra otras palabras sin ningún error. Acá el plan nombra frases tal como se dicen
(«para potenciar tu trabajo») y, dentro de cada frase, la palabra que quiere («potenciar»). Si la frase no aparece, o
aparece más de una vez, o la palabra no está en la frase, falla enseguida con un error que dice qué buscó y qué hay.

Los cortes salen de la lista de cortes del video (<video>.cuts.json). El
plan dice «el corte donde empieza "Hola"» y el tiempo sale de las duraciones de los tramos, no de un número copiado.

Uso típico en un plan:
    SCRIPT = Transcript.load(WORDS_PATH)
    HELLO = SCRIPT.phrase("Hola, soy Guido")
    HELLO["guido"].start            → segundos del video
    HELLO.span("soy Guido")         → las palabras «soy» y «Guido»
    CUTS = CutList.load_for(VIDEO_PATH)
    CUTS.before(HELLO)              → el corte justo antes de «Hola»
"""
import json
import os
import unicodedata
from dataclasses import dataclass

import kinetic_paths  # noqa: F401  (suma verification/, donde están los contratos de la transcripción y los cortes)
from reel_contracts import (CUTS_MANIFEST_SUFFIX, MANIFEST_PIECE_DURATION_KEY, MANIFEST_PIECES_KEY,
                            MANIFEST_SEGMENTS_KEY, MANIFEST_UNVERIFIABLE_KEY, WORD_END_KEY, WORD_START_KEY, WORD_TEXT_KEY, companion_path,
                            cut_times_in_video, find_cuts_manifest, is_multi_source_manifest, manifest_pieces,
                            validate_cuts_format)

# Lo que se saca al comparar palabras: así «trabajo.», «Trabajo» y «trabajo» son la misma.
COMPARISON_PUNCTUATION = "¿?¡!.,;:…«»\"'()[]—-"
# Lo que se saca para mostrar la palabra en pantalla (la regla de los textos: fiel a lo que se dice, en minúscula y
# sin la puntuación del final; los signos de pregunta quedan).
DISPLAY_TRIMMED_PUNCTUATION = ".,;:!¡"
# Un corte cae en el silencio entre dos palabras; con los tiempos redondeados de algunas transcripciones puede
# quedar apenas después del inicio de la palabra siguiente.
CUT_TOLERANCE_SECONDS = 0.05
# Los cortes se suman tramo por tramo: el redondeo evita colas como 21.580099999999998 (un microsegundo no cambia
# ningún cuadro ni ninguna muestra de audio a 48 kHz).
BOUNDARY_DECIMALS = 6


class TranscriptError(ValueError):
    """Una referencia del plan no se puede resolver contra la transcripción o la lista de cortes."""


def normalize(text):
    """Una palabra para comparar: minúscula, sin tildes y sin puntuación."""
    stripped = text.strip().strip(COMPARISON_PUNCTUATION).casefold()
    decomposed = unicodedata.normalize("NFD", stripped)
    return "".join(character for character in decomposed if unicodedata.category(character) != "Mn")


def _tokens(text):
    tokens = [normalize(piece) for piece in text.split()]
    return [token for token in tokens if token]


@dataclass(frozen=True)
class Word:
    """Una palabra de la transcripción: su posición, lo que se transcribió y cuándo suena (segundos del video).
    previous_start es el inicio de la palabra anterior (None en la primera): marca dónde puede caer un corte."""
    index: int
    text: str
    start: float
    end: float
    previous_start: float = None

    @property
    def key(self):
        return normalize(self.text)

    def display_text(self, proper_names=None):
        """Cómo se muestra en pantalla: en minúscula y sin la puntuación del final (salvo «?»). proper_names
        corrige las que van con mayúscula ({"guido": "Guido"})."""
        text = self.text.strip(DISPLAY_TRIMMED_PUNCTUATION).lower()
        return (proper_names or {}).get(text, text)


class Phrase:
    """Palabras seguidas de la transcripción. Se elige una por texto (phrase["trabajo"], o phrase["a", 2] para la
    segunda «a») o un tramo (phrase.span("tu trabajo"))."""

    def __init__(self, words, source):
        if not words:
            raise TranscriptError(f"transcript.Phrase: una frase necesita al menos una palabra ({source})")
        self.words = tuple(words)
        self.source = source

    @property
    def start(self):
        return self.words[0].start

    @property
    def end(self):
        return self.words[-1].end

    @property
    def text(self):
        return " ".join(word.text for word in self.words)

    def __iter__(self):
        return iter(self.words)

    def __len__(self):
        return len(self.words)

    def __repr__(self):
        return f"Phrase(«{self.text}», {self.start:.2f}–{self.end:.2f} s)"

    def __getitem__(self, key):
        if isinstance(key, int):
            return self.words[key]
        text, occurrence = key if isinstance(key, tuple) else (key, None)
        wanted = normalize(text)
        matches = [word for word in self.words if word.key == wanted]
        if not matches:
            raise TranscriptError(f"transcript: «{text}» no está en la frase «{self.text}» ({self.source})")
        if occurrence is None:
            if len(matches) > 1:
                raise TranscriptError(f"transcript: «{text}» aparece {len(matches)} veces en «{self.text}»: pedí cuál "
                                      f"con frase[\"{text}\", 1] … frase[\"{text}\", {len(matches)}] o usá un tramo más "
                                      f"corto (frase.span(...))")
            return matches[0]
        if not 1 <= occurrence <= len(matches):
            raise TranscriptError(f"transcript: «{text}» aparece {len(matches)} vez/veces en «{self.text}»; "
                                  f"no hay una número {occurrence}")
        return matches[occurrence - 1]

    def span(self, text, occurrence=None):
        """Las palabras seguidas de esta frase que dicen text (por ejemplo «tu trabajo»)."""
        return _find(self.words, text, occurrence, f"la frase «{self.text}»", self.source)


def _find(words, text, occurrence, where, source, after_index=-1):
    wanted = _tokens(text)
    if not wanted:
        raise TranscriptError(f"transcript: «{text}» no tiene palabras para buscar")
    keys = [word.key for word in words]
    starts = [position for position in range(len(words) - len(wanted) + 1)
              if keys[position:position + len(wanted)] == wanted and words[position].index > after_index]
    if not starts:
        raise TranscriptError(f"transcript: «{text}» no aparece en {where}{_suggestion(words, wanted)} ({source})")
    if occurrence is None and len(starts) > 1:
        places = ", ".join(f"{words[position].start:.2f} s («{_context(words, position, len(wanted))}»)"
                           for position in starts)
        raise TranscriptError(f"transcript: «{text}» aparece {len(starts)} veces en {where}: {places}. Sumá palabras de "
                              f"antes o después para que sea única, o pasá after= con la frase anterior ({source})")
    if occurrence is not None and not 1 <= occurrence <= len(starts):
        raise TranscriptError(f"transcript: «{text}» aparece {len(starts)} vez/veces en {where}; no hay una número "
                              f"{occurrence} ({source})")
    position = starts[(occurrence or 1) - 1]
    return Phrase(words[position:position + len(wanted)], source)


def _context(words, position, length):
    first = max(0, position - 1)
    return " ".join(word.text for word in words[first:position + length + 1])


def _suggestion(words, wanted):
    """La parte de la transcripción que más se parece a lo buscado (la que comparte más palabras en orden)."""
    best_position, best_score = None, 0
    for position in range(len(words)):
        window = [word.key for word in words[position:position + len(wanted)]]
        score = sum(1 for expected, found in zip(wanted, window) if expected == found)
        if score > best_score:
            best_position, best_score = position, score
    if best_position is None:
        return ""
    near = " ".join(word.text for word in words[best_position:best_position + len(wanted)])
    return f". Lo más parecido: «{near}» en {words[best_position].start:.2f} s"


class Transcript:
    """La transcripción del video (<video>.words.json: [{"word", "start", "end"}, …])."""

    def __init__(self, words, source="transcripción"):
        self.words = []
        for index, item in enumerate(words):
            previous_start = self.words[-1].start if self.words else None
            self.words.append(Word(index, item[WORD_TEXT_KEY], float(item[WORD_START_KEY]), float(item[WORD_END_KEY]),
                                   previous_start))
        self.source = source

    @classmethod
    def load(cls, path):
        try:
            with open(path, encoding="utf-8") as words_file:
                words = json.load(words_file)
        except (OSError, json.JSONDecodeError) as error:
            raise TranscriptError(f"transcript.Transcript.load: no pude leer la transcripción «{path}»: {error}") from error
        return cls(words, os.path.basename(path))

    def phrase(self, text, after=None, occurrence=None):
        """Las palabras seguidas que dicen text. Si aparece más de una vez, falla: sumá palabras o pasá after= (una
        frase o palabra anterior: se busca después de ella)."""
        after_index = -1
        if after is not None:
            after_index = after.words[-1].index if isinstance(after, Phrase) else after.index
        where = "la transcripción" if after is None else f"la transcripción después de «{_label(after)}»"
        return _find(self.words, text, occurrence, where, self.source, after_index)

    def word(self, text, after=None, occurrence=None):
        """Una sola palabra, buscada como phrase()."""
        found = self.phrase(text, after, occurrence)
        if len(found) != 1:
            raise TranscriptError(f"transcript.Transcript.word: «{text}» son {len(found)} palabras; usá phrase()")
        return found[0]


def _label(reference):
    return reference.text if isinstance(reference, (Phrase, Word)) else str(reference)


class CutList:
    """The raw-file segments that make up the video, and the moments of the video where each cut falls.

    With a video joined from clips of several raw files (the multi-source form of the list, cutting/join_clips.py) the
    cuts are those inside each piece plus the joins between pieces, and segments are the segments of every piece, in
    order (each one in seconds of its own raw file)."""

    def __init__(self, segments, source="lista de cortes", pieces=None):
        self.segments = [(float(start), float(end)) for start, end in segments]
        self.source = source
        if pieces is None:
            pieces = [{MANIFEST_SEGMENTS_KEY: self.segments,
                       MANIFEST_PIECE_DURATION_KEY: sum(end - start for start, end in self.segments)}]
        self.duration = sum(float(piece[MANIFEST_PIECE_DURATION_KEY]) for piece in pieces)
        # the end of the last segment is the end of the video, not a cut (reel_contracts.cut_times_in_video)
        self.boundaries = [round(time, BOUNDARY_DECIMALS) for time in cut_times_in_video({MANIFEST_PIECES_KEY: pieces})]

    @classmethod
    def from_manifest(cls, manifest, source="lista de cortes"):
        """The cuts list read from a JSON, in any of its forms with segments (single source or multi-source)."""
        try:
            validate_cuts_format(manifest, source)
            if is_multi_source_manifest(manifest):
                pieces = manifest_pieces(manifest)
                segments = [segment for piece in pieces for segment in piece[MANIFEST_SEGMENTS_KEY]]
                return cls(segments, source, pieces)
            return cls(manifest[MANIFEST_SEGMENTS_KEY], source)
        except (KeyError, TypeError, ValueError) as error:
            raise TranscriptError(f"transcript.CutList: revisá los tramos de «{source}» ({error})") from error

    @classmethod
    def load(cls, path, *, allow_unverifiable=False):
        """Only the renderer can use an explicitly unverifiable list without taking cuts from it."""
        try:
            with open(path, encoding="utf-8") as manifest_file:
                manifest = json.load(manifest_file)
        except (OSError, json.JSONDecodeError) as error:
            raise TranscriptError(f"transcript.CutList.load: no pude leer la lista de cortes «{path}»: {error}") from error
        if isinstance(manifest, dict) and MANIFEST_UNVERIFIABLE_KEY in manifest:
            try:
                validate_cuts_format(manifest, os.path.basename(path))
            except ValueError as error:
                raise TranscriptError(f"transcript.CutList.load: {error}") from error
            if allow_unverifiable:
                return None
            raise TranscriptError(f"transcript.CutList.load: «{path}» no tiene cortes verificables para el plan")
        return cls.from_manifest(manifest, os.path.basename(path))

    @classmethod
    def load_for(cls, video_path):
        """Load the cuts list next to the video."""
        path = find_cuts_manifest(video_path)
        if path is None:
            raise TranscriptError(f"transcript.CutList.load_for: no encontré "
                                  f"«{os.path.basename(companion_path(video_path, CUTS_MANIFEST_SUFFIX))}» al lado de "
                                  f"«{video_path}»")
        return cls.load(path)

    def before(self, reference):
        """El corte justo antes de una frase o palabra: el que cae entre el inicio de la palabra anterior y el de esta.
        Falla si no hay ningún corte ahí."""
        first = reference.words[0] if isinstance(reference, Phrase) else reference
        lower = first.previous_start if first.previous_start is not None else -CUT_TOLERANCE_SECONDS
        candidates = [time for time in self.boundaries if lower < time <= first.start + CUT_TOLERANCE_SECONDS]
        if not candidates:
            nearest = min(self.boundaries, key=lambda time: abs(time - first.start), default=None)
            hint = f"; el corte más cercano está en {nearest:.2f} s" if nearest is not None else ""
            raise TranscriptError(f"transcript.CutList.before: no hay un corte justo antes de «{_label(reference)}» "
                                  f"({first.start:.2f} s){hint} ({self.source})")
        return candidates[-1]
