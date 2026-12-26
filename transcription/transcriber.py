"""Transcripción precisa de un archivo: audio → tramos en silencios → modelo → palabras con tiempos de la voz.

No sabe nada de la terminal: el CLI (`transcribe.py`) muestra el avance con on_progress.
"""
import json
import os
import time
from dataclasses import dataclass, field

import repo_paths  # noqa: F401
from voice_analysis import anchored_speech, analyze, load_mono, speech_windows, voice_windows  # noqa: E402
from glossary import apply_glossary  # noqa: E402
from speech_model import decode  # noqa: E402
from word_timing import VoiceTiming, assemble_words, close_short_gaps, refine_with_voice, to_json_items  # noqa: E402
from settings import (CONFIDENCE_DECIMALS, DOUBTFUL_CONFIDENCE, MAX_CHUNK_SECONDS, MAX_EARLY_SHIFT_SECONDS,  # noqa: E402
                        MAX_EARLY_WORDS, MAX_END_EXTENSION_SECONDS, MAX_ONSET_DELAY_SECONDS, MIN_BOUNDARY_SILENCE_SECONDS,
                        MIN_CHUNK_SECONDS, MIN_SHARED_WORD_SECONDS, MIN_ONSET_RUN_SECONDS, MIN_WORD_SECONDS, ONSET_LEAD_SECONDS,
                        SPEECH_BREATH_MIN_SECONDS, SPEECH_SIBILANT_EXCESS_DB, TEMPORARY_SUFFIX, TEXT_SUFFIX,
                        TIME_DECIMALS, VOICE_GAP_TOLERANCE_SECONDS)
from audio_chunks import split_into_chunks  # noqa: E402
from reel_contracts import WORDS_SUFFIX  # noqa: E402
from thresholds import ANALYSIS_SAMPLE_RATE, ENERGY_WINDOW_SECONDS  # noqa: E402

VOICE_TIMING = VoiceTiming(window_seconds=ENERGY_WINDOW_SECONDS, max_end_extension=MAX_END_EXTENSION_SECONDS,
                           max_onset_delay=MAX_ONSET_DELAY_SECONDS, min_onset_run=MIN_ONSET_RUN_SECONDS,
                           onset_lead=ONSET_LEAD_SECONDS, min_word=MIN_WORD_SECONDS,
                           max_early_shift=MAX_EARLY_SHIFT_SECONDS, max_early_words=MAX_EARLY_WORDS,
                           min_shared_word=MIN_SHARED_WORD_SECONDS)


@dataclass
class Transcription:
    source: str
    words: list
    chunks: list
    audio_seconds: float
    elapsed_seconds: float
    glossary_replacements: int = 0
    outputs: dict = field(default_factory=dict)

    @property
    def text(self):
        return " ".join(word.text for word in self.words)

    @property
    def doubtful(self):
        return [word for word in self.words if word.confidence < DOUBTFUL_CONFIDENCE]

    @property
    def forced_chunks(self):
        return [chunk for chunk in self.chunks if chunk.forced]


@dataclass
class VoiceMasks:
    """Per 10 ms window: where there is no silence (to split into chunks) and where there is speech (to place words).

    sound: where something sounds, window by window, without filling gaps except inside words (for cutting: between a
    mouth noise and the voice that follows there may be 0.05 s of silence, and a cut can go there)."""
    not_silent: list
    speech: list
    energy: object
    sound: list


def voice_masks(samples):
    """Las dos máscaras con los huecos cortos (una «t», una «p») rellenos, y la energía de cada ventana.

    Para partir en tramos alcanza con que no haya silencio (una respiración tampoco es lugar para cortar); para
    ubicar las palabras, la respiración no cuenta como voz, aunque en una habitación silenciosa suba tanto como una
    «s» (speech_windows la reconoce por el timbre)."""
    return voice_masks_from_analysis(analyze(samples))


def voice_masks_from_analysis(analysis):
    """Las máscaras de voice_masks a partir de un análisis ya hecho (el corte lo usa también para el chequeo de
    cortes del verificador, así el audio se analiza una sola vez)."""
    gap_windows = int(round(VOICE_GAP_TOLERANCE_SECONDS / ENERGY_WINDOW_SECONDS))
    # Only the words' voice: a mouth noise or a breath far from the strong voice is neither the start nor the end of a
    # word (in IMG_5022, «Con» started on a mouth noise 0.37 s before the voice)
    speech = close_short_gaps(anchored_speech(analysis, speech_windows(analysis, SPEECH_SIBILANT_EXCESS_DB,
                                                                       SPEECH_BREATH_MIN_SECONDS)), gap_windows)
    raw_sound = voice_windows(analysis)
    sound = [bool(word) or bool(other) for word, other in zip(speech, raw_sound)]
    return VoiceMasks(close_short_gaps(raw_sound, gap_windows), speech, analysis.energy, sound)


def transcribe_samples(samples, recognizer, rules, source="", on_progress=None):
    """Transcribe audio mono a ANALYSIS_SAMPLE_RATE. on_progress(hechos, total) se llama después de cada tramo."""
    started = time.monotonic()
    audio_seconds = len(samples) / ANALYSIS_SAMPLE_RATE
    masks = voice_masks(samples)
    chunks = split_into_chunks(masks.not_silent, masks.energy, ENERGY_WINDOW_SECONDS, audio_seconds, MIN_CHUNK_SECONDS,
                               MAX_CHUNK_SECONDS, MIN_BOUNDARY_SILENCE_SECONDS)
    words = []
    for done, chunk in enumerate(chunks, start=1):
        first, last = int(chunk.start * ANALYSIS_SAMPLE_RATE), int(chunk.end * ANALYSIS_SAMPLE_RATE)
        words += assemble_words(decode(recognizer, samples[first:last], ANALYSIS_SAMPLE_RATE), chunk.start)
        if on_progress:
            on_progress(done, len(chunks))
    words = refine_with_voice(words, masks.speech, VOICE_TIMING)
    words, replacements = apply_glossary(words, rules)
    return Transcription(source, words, chunks, audio_seconds, time.monotonic() - started, replacements)


def transcribe_file(path, recognizer, rules, on_progress=None):
    return transcribe_samples(load_mono(path), recognizer, rules, path, on_progress)


def output_paths(source, folder):
    base = os.path.join(folder, os.path.splitext(os.path.basename(source))[0])
    return {"txt": base + TEXT_SUFFIX, "words": base + WORDS_SUFFIX}


def _write_atomically(path, content):
    temporary = path + TEMPORARY_SUFFIX
    with open(temporary, "w", encoding="utf-8", newline="\n") as output_file:
        output_file.write(content)
    os.replace(temporary, path)


def write_outputs(transcription, folder):
    """Escribe <nombre>.txt y <nombre>.words.json en folder (nunca encima del archivo de entrada)."""
    paths = output_paths(transcription.source, folder)
    source = os.path.normcase(os.path.abspath(transcription.source))
    if any(os.path.normcase(os.path.abspath(path)) == source for path in paths.values()):
        raise ValueError(f"transcriber.write_outputs: la salida pisaría el archivo original «{transcription.source}»")
    os.makedirs(folder, exist_ok=True)
    _write_atomically(paths["txt"], transcription.text + "\n")
    items = to_json_items(transcription.words, TIME_DECIMALS, CONFIDENCE_DECIMALS)
    _write_atomically(paths["words"], json.dumps(items, ensure_ascii=False, indent=1) + "\n")
    transcription.outputs = paths
    return paths
