"""The pauses between words inside each segment: which ones are intentional, which ones are shortened and where to cut.

Guido, 03/12/2026: «hay que distinguir bien las pausas no intencionales de las pausas intencionales. Por ejemplo,
cuando me estoy cebando el mate, esa pausa es intencional. Pero la pausa […] de los pasos y las reglas no es
intencional». Each pause is measured from the real voice of one word to that of the next and classified without AI,
from signals (cut_settings.py holds the thresholds and where they come from):

- **action** (kept): the person does something; the raw file moves much more than while speaking (pause_signals.py,
  always on the voice's raw file, never on an edited video);
- **emphasis** (capped at EMPHASIS_MAX_SECONDS): the next word starts louder without the pitch dropping, or it is a
  keyword (--emphasis);
- **sentence** (capped at SENTENCE_MAX_SECONDS): there is a punctuation mark;
- **unintentional** (a hesitation, shortened to UNINTENTIONAL_TARGET_SECONDS): in the middle of a phrase, with none of
  the above;
- **micro** (left alone) and **with voice** (an untranscribed filler inside: left alone).

Each classification carries a confidence (low if a signal is close to its threshold or the signals contradict each
other) so that Claude reviews those (review_pauses.py) and the person only sees the doubtful ones. The marks of
<raw>.pause_marks.json win (the person's over Claude's), then --keep-pause and then the classification; --keep-pauses
shortens none. When shortening, the segment is split in two with place_end and place_start (the same edges as any
cut: in silence, without eating a word and with the verifier's check).
"""
import json
import math
import os
import unicodedata
from dataclasses import dataclass, field

import cutting_paths  # noqa: F401
from cut_points import CutAir, PlacedSegment, PlacementError, place_end, place_start, voice_onset  # noqa: E402
from cut_settings import (ACTION_MIN_MOTION_RATIO, ACTION_MIN_SECONDS, DURATION_CONFIDENCE_MARGIN_SECONDS,  # noqa: E402
                          EMPHASIS_MAX_SECONDS, EMPHASIS_MIN_ENERGY_JUMP_DB, EMPHASIS_MIN_PITCH_JUMP_SEMITONES,
                          ENERGY_CONFIDENCE_MARGIN_DB, MICRO_PAUSE_MAX_SECONDS, MIN_LEAD_BEFORE_VOICE_SECONDS,
                          MIN_OUT_TAIL_SECONDS, MIN_SHORTENING_GAIN_SECONDS, MOTION_CONFIDENCE_MARGIN, MOTION_MIN_TYPICAL,
                          NEIGHBOR_GUARD_SECONDS, PAUSE_LEAD_SHARE, PAUSE_LISTED_MIN_SECONDS, PAUSE_MAX_LEAD_SECONDS,
                          SENTENCE_MAX_SECONDS, SENTENCE_PUNCTUATION, UNINTENTIONAL_TARGET_SECONDS)
from pause_signals import Prosody, measure_prosody  # noqa: E402
from reel_contracts import (PAUSE_AFTER_KEY, PAUSE_BEFORE_KEY, PAUSE_CONFIDENCE_HIGH, PAUSE_CONFIDENCE_KEY,  # noqa: E402
                            PAUSE_CONFIDENCE_LOW, PAUSE_CONFIDENCE_REASONS_KEY, PAUSE_DECIDED_BY_CLASSIFIER,
                            PAUSE_DECIDED_BY_CLAUDE_MARK, PAUSE_DECIDED_BY_KEEP_PAUSE, PAUSE_DECIDED_BY_KEEP_PAUSES,
                            PAUSE_DECIDED_BY_KEY, PAUSE_DECIDED_BY_PERSON_MARK, PAUSE_DURATION_KEY, PAUSE_END_KEY,
                            PAUSE_ID_KEY, PAUSE_KIND_ACTION, PAUSE_KIND_EMPHASIS, PAUSE_KIND_KEY, PAUSE_KIND_MICRO,
                            PAUSE_KIND_SENTENCE, PAUSE_KIND_UNINTENTIONAL, PAUSE_KIND_WITH_VOICE, PAUSE_MARK_AT_KEY,
                            PAUSE_MARK_AUTHOR_CLAUDE, PAUSE_MARK_AUTHOR_KEY, PAUSE_MARK_DECISION_KEY,
                            PAUSE_MARK_DECISIONS, PAUSE_MARK_KEEP, PAUSE_MARK_KEY, PAUSE_MARK_NEEDS_REVIEW_KEY,
                            PAUSE_MARK_NOTE_KEY, PAUSE_MARK_SHORTEN, PAUSE_MARKS_KEY, PAUSE_MARKS_SCHEMA,
                            PAUSE_REASONS_KEY, PAUSE_RESULT_DURATION_KEY, PAUSE_SEGMENT_KEY, PAUSE_SHORTENED_KEY,
                            PAUSE_SIGNALS_KEY, PAUSE_START_KEY, PAUSE_WORD_INDEX_KEY, PAUSE_WORD_TEXT_KEY,
                            PAUSES_LIST_KEY, PAUSES_MOTION_SOURCE_KEY, PAUSES_SCHEMA, PAUSES_SCHEMA_KEY,
                            PAUSES_SOURCE_KEY, PAUSES_TRANSCRIPT_KEY, pause_id)
from voice_pacing import target_seconds, unquoted
from thresholds import ENERGY_WINDOW_SECONDS  # noqa: E402

KIND_LABELS = {PAUSE_KIND_MICRO: "micropausa", PAUSE_KIND_UNINTENTIONAL: "no intencional (duda)",
               PAUSE_KIND_SENTENCE: "entre oraciones", PAUSE_KIND_EMPHASIS: "énfasis",
               PAUSE_KIND_ACTION: "acción", PAUSE_KIND_WITH_VOICE: "con voz adentro"}
DECIDER_LABELS = {PAUSE_DECIDED_BY_CLASSIFIER: "medición", PAUSE_DECIDED_BY_PERSON_MARK: "marca de la persona",
                  PAUSE_DECIDED_BY_CLAUDE_MARK: "marca de Claude", PAUSE_DECIDED_BY_KEEP_PAUSE: "--keep-pause",
                  PAUSE_DECIDED_BY_KEEP_PAUSES: "--keep-pauses"}
ROUND_DECIMALS = 3


class MarksError(ValueError):
    """The marks file cannot be read or a mark cannot be written: the message says what to do."""


def normalized(text):
    """For comparing words: lowercase, without accents or punctuation."""
    plain = unicodedata.normalize("NFD", text.lower())
    return "".join(character for character in plain
                   if character.isalnum() and unicodedata.category(character) != "Mn")


@dataclass
class Pause:
    """A pause between words[before_index] and the next word, in seconds of the raw file (from voice to voice)."""
    id: str
    segment: int
    before_index: int
    before_text: str
    after_text: str
    start: float
    end: float
    kind: str = PAUSE_KIND_MICRO
    reasons: list = field(default_factory=list)
    signals: dict = field(default_factory=dict)
    confidence: str = PAUSE_CONFIDENCE_HIGH
    confidence_reasons: list = field(default_factory=list)
    decided_by: str = PAUSE_DECIDED_BY_CLASSIFIER
    target: float = None          # the length it must end up with (None: as is)
    result_duration: float = None
    shortened: bool = False
    mark: dict = None

    @property
    def after_index(self):
        return self.before_index + 1

    @property
    def duration(self):
        return self.end - self.start

    def as_dict(self):
        """The shape of <cut>.pauses.json (reel_contracts.py)."""
        def rounded(value):
            return None if value is None else round(value, ROUND_DECIMALS)
        return {PAUSE_ID_KEY: self.id, PAUSE_SEGMENT_KEY: self.segment,
                PAUSE_BEFORE_KEY: {PAUSE_WORD_INDEX_KEY: self.before_index, PAUSE_WORD_TEXT_KEY: self.before_text},
                PAUSE_AFTER_KEY: {PAUSE_WORD_INDEX_KEY: self.after_index, PAUSE_WORD_TEXT_KEY: self.after_text},
                PAUSE_START_KEY: rounded(self.start), PAUSE_END_KEY: rounded(self.end),
                PAUSE_DURATION_KEY: rounded(self.duration), PAUSE_KIND_KEY: self.kind, PAUSE_REASONS_KEY: self.reasons,
                PAUSE_SIGNALS_KEY: {key: (rounded(value) if isinstance(value, float) else value)
                                    for key, value in self.signals.items()},
                PAUSE_CONFIDENCE_KEY: self.confidence, PAUSE_CONFIDENCE_REASONS_KEY: self.confidence_reasons,
                PAUSE_DECIDED_BY_KEY: self.decided_by, PAUSE_RESULT_DURATION_KEY: rounded(self.result_duration),
                PAUSE_SHORTENED_KEY: self.shortened, PAUSE_MARK_KEY: self.mark}


@dataclass(frozen=True)
class PauseOptions:
    """What the person asked for: keep_all (--keep-pauses), keep_pairs (--keep-pause ANTES DESPUES, normalized),
    emphasis_words (--emphasis, normalized) and the marks (resolve_marks: id → (person's mark, Claude's mark))."""
    keep_all: bool = False
    keep_pairs: tuple = ()
    emphasis_words: tuple = ()
    marks: dict = field(default_factory=dict)
    natural: bool = False


def _voice_inside(speech, start, end):
    """Is there voice (from an untranscribed word) between start and end, away from the edges?"""
    first = int(math.ceil((start + NEIGHBOR_GUARD_SECONDS) / ENERGY_WINDOW_SECONDS))
    last = int(math.floor((end - NEIGHBOR_GUARD_SECONDS) / ENERGY_WINDOW_SECONDS))
    return any(speech[index] for index in range(max(0, first), min(len(speech), last)))


def _punctuation(text, natural):
    ending = (unquoted(text) if natural else text)[-1:]
    return ending if ending and ending in SENTENCE_PUNCTUATION else None


def _phrase_start(words, first_index, before_index, natural=False):
    """The start of the phrase of words[before_index], within the segment: the word after the last punctuation."""
    for index in range(before_index - 1, first_index - 1, -1):
        if _punctuation(words[index].text, natural):
            return index + 1
    return first_index


def _near(value, threshold, margin):
    return value is not None and abs(value - threshold) < margin


def classify(pause, prosody, motion_ratio, voice_inside, is_emphasis_word, *, natural=False):
    """Sets the kind, reasons, signals and confidence of pause (measured, without AI)."""
    punctuation = _punctuation(pause.before_text, natural)
    prosody = prosody or Prosody()
    pause.signals = {"punctuation": punctuation, "motion_ratio": motion_ratio,
                     "energy_jump_db": prosody.energy_jump_db, "pitch_jump_semitones": prosody.pitch_jump_semitones,
                     "closing_fall_semitones": prosody.closing_fall_semitones, "emphasis_word": is_emphasis_word,
                     "voice_inside": voice_inside}
    duration = pause.duration
    low = []
    stressed = (prosody.energy_jump_db is not None and prosody.energy_jump_db >= EMPHASIS_MIN_ENERGY_JUMP_DB
                and (prosody.pitch_jump_semitones is None
                     or prosody.pitch_jump_semitones >= EMPHASIS_MIN_PITCH_JUMP_SEMITONES))
    moving = duration >= ACTION_MIN_SECONDS and motion_ratio is not None and motion_ratio >= ACTION_MIN_MOTION_RATIO
    if voice_inside:
        pause.kind, pause.reasons = PAUSE_KIND_WITH_VOICE, ["hay voz sin transcribir adentro (¿una muletilla?)"]
    elif duration <= MICRO_PAUSE_MAX_SECONDS:
        pause.kind, pause.reasons = PAUSE_KIND_MICRO, [f"dura {_decimal(duration)} s: una micropausa natural"]
        if _near(duration, MICRO_PAUSE_MAX_SECONDS, DURATION_CONFIDENCE_MARGIN_SECONDS):
            low.append("dura casi lo mismo que el máximo de una micropausa")
    elif moving:
        pause.kind = PAUSE_KIND_ACTION
        pause.reasons = [f"el crudo se mueve {_decimal(motion_ratio, 1)} veces más que mientras habla (una acción)"]
    elif is_emphasis_word:
        pause.kind, pause.reasons = PAUSE_KIND_EMPHASIS, [f"«{pause.after_text}» es una palabra clave (--emphasis)"]
    elif stressed:
        pause.kind = PAUSE_KIND_EMPHASIS
        pause.reasons = [f"«{pause.after_text}» arranca {_decimal(prosody.energy_jump_db, 1)} dB más fuerte que la frase"
                         + ("" if prosody.pitch_jump_semitones is None else
                            f" y {_decimal(prosody.pitch_jump_semitones, 1)} semitonos de tono")]
    elif punctuation:
        pause.kind, pause.reasons = PAUSE_KIND_SENTENCE, [f"hay un «{punctuation}» entre las palabras"]
    else:
        pause.kind = PAUSE_KIND_UNINTENTIONAL
        pause.reasons = ["en el medio de una frase, sin signo, sin salto de voz ni movimiento: una duda"]
    if pause.kind not in (PAUSE_KIND_WITH_VOICE, PAUSE_KIND_MICRO):
        if _near(prosody.energy_jump_db, EMPHASIS_MIN_ENERGY_JUMP_DB, ENERGY_CONFIDENCE_MARGIN_DB):
            low.append(f"el salto de energía ({_decimal(prosody.energy_jump_db, 1)} dB) está cerca del umbral de énfasis")
        if duration >= ACTION_MIN_SECONDS and _near(motion_ratio, ACTION_MIN_MOTION_RATIO, MOTION_CONFIDENCE_MARGIN):
            low.append(f"el movimiento ({_decimal(motion_ratio, 1)} veces) está cerca del umbral de acción")
        if _near(duration, ACTION_MIN_SECONDS, DURATION_CONFIDENCE_MARGIN_SECONDS) and motion_ratio and \
                motion_ratio >= ACTION_MIN_MOTION_RATIO:
            low.append("dura casi lo mismo que el mínimo de una acción y el crudo se mueve")
        if stressed and pause.kind == PAUSE_KIND_ACTION:
            low.append("se mueve y además la palabra que sigue se remarca")
        if pause.kind == PAUSE_KIND_UNINTENTIONAL and prosody.energy_jump_db is None:
            low.append("no se pudo medir la voz de la palabra que sigue")
        if pause.kind == PAUSE_KIND_SENTENCE and stressed is False and duration > 3 * SENTENCE_MAX_SECONDS \
                and (motion_ratio or 0) >= ACTION_MIN_MOTION_RATIO - MOTION_CONFIDENCE_MARGIN:
            low.append("es muy larga y el crudo se mueve algo: ¿una acción?")
    pause.confidence = PAUSE_CONFIDENCE_LOW if low else PAUSE_CONFIDENCE_HIGH
    pause.confidence_reasons = low
    return pause


def _decimal(value, decimals=2):
    return f"{value:.{decimals}f}".replace(".", ",")


def class_target(pause):
    """The pause's resulting length according to its kind (None: as is)."""
    if pause.kind == PAUSE_KIND_UNINTENTIONAL:
        return UNINTENTIONAL_TARGET_SECONDS
    if pause.kind == PAUSE_KIND_SENTENCE:
        return SENTENCE_MAX_SECONDS
    if pause.kind == PAUSE_KIND_EMPHASIS:
        return EMPHASIS_MAX_SECONDS
    return None


def _natural_target(pause):
    """Preserve expressive and ambiguous intervals for review on the source."""
    if pause.kind in (PAUSE_KIND_ACTION, PAUSE_KIND_WITH_VOICE, PAUSE_KIND_EMPHASIS, PAUSE_KIND_MICRO):
        return None
    fall = pause.signals.get("closing_fall_semitones")
    if (pause.confidence == PAUSE_CONFIDENCE_LOW or pause.signals.get("energy_jump_db") is None
            or (pause.kind == PAUSE_KIND_SENTENCE and (fall is None or fall > 0))):
        pause.confidence = PAUSE_CONFIDENCE_LOW
        pause.confidence_reasons.append("Escuchá la frase completa. No hay señales suficientes para acortar.")
        return None
    if pause.kind == PAUSE_KIND_SENTENCE:
        return target_seconds(pause.before_text)
    return class_target(pause)


def decide(pause, options):
    """Who decides and the resulting length: --keep-pauses > person's mark > Claude's > --keep-pause > kind."""
    selected_target = _natural_target if options.natural else class_target
    person, claude = options.marks.get(pause.id, (None, None))
    if options.keep_all:
        pause.decided_by, target = PAUSE_DECIDED_BY_KEEP_PAUSES, None
    elif person or claude:
        mark = person or claude
        pause.mark = mark
        pause.decided_by = PAUSE_DECIDED_BY_PERSON_MARK if person else PAUSE_DECIDED_BY_CLAUDE_MARK
        decision = mark[PAUSE_MARK_DECISION_KEY]
        target = (None if decision == PAUSE_MARK_KEEP else
                  UNINTENTIONAL_TARGET_SECONDS if decision == PAUSE_MARK_SHORTEN else selected_target(pause))
    elif (normalized(pause.before_text), normalized(pause.after_text)) in options.keep_pairs:
        pause.decided_by, target = PAUSE_DECIDED_BY_KEEP_PAUSE, None
    else:
        pause.decided_by = PAUSE_DECIDED_BY_CLASSIFIER
        target = selected_target(pause)
    if target is not None and pause.duration - target < MIN_SHORTENING_GAIN_SECONDS:
        target = None
    pause.target = target
    return pause


def find_pauses(words, placed, masks, raw_name, analysis=None, samples=None, motion=None, options=PauseOptions()):
    """Each pause of at least PAUSE_LISTED_MIN_SECONDS between two words of the same segment requested by text,
    classified and decided. motion (pause_signals.Motion, from the voice's raw file) and analysis/samples (for the
    prosody) may be missing: without them those signals stay None."""
    typical = None
    if motion is not None:
        typical = motion.typical_while_speaking([(word.start, word.end) for word in words])
        typical = None if typical is None else max(typical, MOTION_MIN_TYPICAL)
    pauses = []
    for number, segment in enumerate(placed, start=1):
        if segment.first_index is None:
            continue
        for index in range(segment.first_index, segment.last_index):
            before, after = words[index], words[index + 1]
            onset = voice_onset(masks.speech, after, before.end)
            if onset - before.end < PAUSE_LISTED_MIN_SECONDS:
                continue
            pause = Pause(pause_id(raw_name, index, before.text, after.text), number, index, before.text, after.text,
                          before.end, onset)
            prosody = None
            if analysis is not None and samples is not None:
                phrase = words[_phrase_start(words, segment.first_index, index, options.natural):index + 1]
                prosody = measure_prosody(analysis, samples, phrase, before, after)
            motion_ratio = None
            if motion is not None and typical:
                peak = motion.peak_between(before.end, onset)
                motion_ratio = None if peak is None else peak / typical
            classify(pause, prosody, motion_ratio, _voice_inside(masks.speech, before.end, onset),
                     normalized(after.text) in options.emphasis_words, natural=options.natural)
            pauses.append(decide(pause, options))
    return pauses


def _pause_air(target):
    """(air before the next voice, air after the previous word) so that the pause ends up at target."""
    lead = max(MIN_LEAD_BEFORE_VOICE_SECONDS, min(PAUSE_MAX_LEAD_SECONDS, target * PAUSE_LEAD_SHARE))
    return lead, max(MIN_OUT_TAIL_SECONDS, target - lead)


def shorten_pauses(placed, words, masks, frames_per_second, duration, pauses, probe=None):
    """Splits the segments at each pause that must be shortened: the first one ends after the previous word and the
    next one starts before the following word's voice, with the edges of any cut (in silence, without eating
    anything). If it cannot be placed, the pause stays as it was (with the reason). Returns the new segments."""
    by_segment = {}
    for pause in pauses:
        pause.result_duration = pause.duration
        if pause.target is not None:
            by_segment.setdefault(pause.segment, []).append(pause)
    result = []
    for number, segment in enumerate(placed, start=1):
        todo = sorted(by_segment.get(number, []), key=lambda pause: pause.before_index)
        start, first, lead = segment.start, segment.first_index, segment.lead
        for pause in todo:
            lead_air, tail_air = _pause_air(pause.target)
            try:
                end, end_aligned = place_end(words, pause.before_index, masks, frames_per_second, duration,
                                             is_last=False, air=CutAir(lead_air, tail_air, ending_air=False), probe=probe)
                next_start, start_aligned = place_start(words, pause.after_index, masks, frames_per_second,
                                                        CutAir(lead_air, tail_air, ending_air=False), probe)
            except PlacementError as error:
                pause.reasons = pause.reasons + [f"no se pudo achicar: {error}"]
                continue
            onset = pause.end
            remaining = (end - pause.start) + (onset - next_start)
            if end >= next_start or not end_aligned or not start_aligned or \
                    pause.duration - remaining < MIN_SHORTENING_GAIN_SECONDS / 2:
                pause.reasons = pause.reasons + ["no se pudo achicar sin comerse sonido de las palabras"]
                continue
            result.append(PlacedSegment(start, end, segment.request, first, pause.before_index, lead,
                                        end - words[pause.before_index].end, segment.aligned))
            start, first, lead = next_start, pause.after_index, onset - next_start
            pause.shortened, pause.result_duration = True, remaining
            pause.signals.update(tail_ms=round((end - pause.start) * 1000),
                                 lead_ms=round((onset - next_start) * 1000),
                                 removed_ms=round((pause.duration - remaining) * 1000))
        result.append(PlacedSegment(start, segment.end, segment.request, first, segment.last_index, lead,
                                    segment.tail, segment.aligned))
    return result


def pauses_document(pauses, source, transcript, motion_source):
    """<cut>.pauses.json (reel_contracts.py)."""
    return {PAUSES_SCHEMA_KEY: PAUSES_SCHEMA, PAUSES_SOURCE_KEY: source, PAUSES_TRANSCRIPT_KEY: transcript,
            PAUSES_MOTION_SOURCE_KEY: motion_source, PAUSES_LIST_KEY: [pause.as_dict() for pause in pauses]}


# ── Marks (<raw>.pause_marks.json) ──

def load_marks(path):
    """The marks in the file (an empty list if it does not exist). MarksError if it is broken."""
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as marks_file:
            document = json.load(marks_file)
    except (OSError, json.JSONDecodeError) as error:
        raise MarksError(f"no pude leer las marcas de pausas «{path}»: {error}") from error
    marks = document.get(PAUSE_MARKS_KEY) if isinstance(document, dict) else None
    if not isinstance(marks, list):
        raise MarksError(f"«{os.path.basename(path)}» tiene que tener «{PAUSE_MARKS_KEY}»: una lista de marcas "
                         f"({{\"{PAUSE_ID_KEY}\", \"{PAUSE_MARK_DECISION_KEY}\", \"{PAUSE_MARK_AUTHOR_KEY}\", …}})")
    for number, mark in enumerate(marks, start=1):
        if not isinstance(mark, dict) or not isinstance(mark.get(PAUSE_ID_KEY), str) or \
                mark.get(PAUSE_MARK_DECISION_KEY) not in PAUSE_MARK_DECISIONS or \
                not isinstance(mark.get(PAUSE_MARK_AUTHOR_KEY), str) or not mark[PAUSE_MARK_AUTHOR_KEY].strip():
            raise MarksError(f"la marca {number} de «{os.path.basename(path)}» tiene que tener «{PAUSE_ID_KEY}», "
                             f"«{PAUSE_MARK_DECISION_KEY}» ({', '.join(PAUSE_MARK_DECISIONS)}) y «{PAUSE_MARK_AUTHOR_KEY}»")
    return marks


def is_claude(mark):
    return mark[PAUSE_MARK_AUTHOR_KEY].strip().lower() == PAUSE_MARK_AUTHOR_CLAUDE


def resolve_marks(marks):
    """id → (the person's latest mark or None, Claude's latest or None)."""
    resolved = {}
    for mark in marks:
        person, claude = resolved.get(mark[PAUSE_ID_KEY], (None, None))
        resolved[mark[PAUSE_ID_KEY]] = (person, mark) if is_claude(mark) else (mark, claude)
    return resolved


def orphan_marks(marks, pauses):
    """The marks whose pause is not in this cut (the cut or the transcription changed)."""
    known = {pause.id for pause in pauses}
    return [mark for mark in marks if mark[PAUSE_ID_KEY] not in known]


def write_mark(path, source, mark_id, decision, author, at, needs_review=False, note=None):
    """Saves the mark (replacing the same author's mark for that pause), creating the marks folder if needed. A
    Claude mark never overrides one from the person: MarksError if the pause already has one."""
    if decision not in PAUSE_MARK_DECISIONS:
        raise MarksError(f"la decisión «{decision}» no existe: usá {', '.join(PAUSE_MARK_DECISIONS)}")
    marks = load_marks(path)
    mark = {PAUSE_ID_KEY: mark_id, PAUSE_MARK_DECISION_KEY: decision, PAUSE_MARK_AUTHOR_KEY: author,
            PAUSE_MARK_AT_KEY: at, PAUSE_MARK_NEEDS_REVIEW_KEY: bool(needs_review)}
    if note:
        mark[PAUSE_MARK_NOTE_KEY] = note
    claude = is_claude(mark)
    if claude and resolve_marks(marks).get(mark_id, (None, None))[0] is not None:
        raise MarksError(f"la pausa {mark_id} ya tiene una marca de la persona: Claude no la pisa")
    kept = [existing for existing in marks
            if existing[PAUSE_ID_KEY] != mark_id or is_claude(existing) != claude]
    document = {PAUSES_SCHEMA_KEY: PAUSE_MARKS_SCHEMA, PAUSES_SOURCE_KEY: source, PAUSE_MARKS_KEY: kept + [mark]}
    temporary = path + ".tmp"
    folder = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as error:
        raise MarksError(f"no pude crear la carpeta de las marcas «{folder}»: {error}") from error
    with open(temporary, "w", encoding="utf-8") as marks_file:
        json.dump(document, marks_file, ensure_ascii=False, indent=1)
        marks_file.write("\n")
    os.replace(temporary, path)
    return mark
