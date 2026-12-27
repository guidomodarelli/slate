"""Pruebas del corte del crudo (cutting/).

Correr con el Python del kit (no necesita pytest):  python cutting/tests/test_cutting.py

La mayoría usa un crudo sintético que se arma en una carpeta temporal (tonos en la banda de la voz como «palabras», con
ruido de habitación entre medio), así corren en cualquier compu. Las que usan los crudos reales («2 Raw/EXEN6302.MP4»
e «IMG_4554.MOV», que no están en git) se omiten si no están. Nada se escribe en «2 Raw» ni en «3 Edited».
"""
import json
import math
import os
import shlex
import subprocess
import sys
import tempfile
import traceback
import unittest
from fractions import Fraction

import numpy as np

CUTTING_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, CUTTING_FOLDER)

import cutting_paths  # noqa: E402
from cli_common import use_utf8_output  # noqa: E402
from checks import check_cuts, find_ending_problems, load_words, probe_video  # noqa: E402
from cut_manifest import ManifestError, attach_to_reel  # noqa: E402
from reel_contracts import find_cuts_manifest, rebase_cuts_manifest, relative_path  # noqa: E402
from cut_points import (CutAir, PlacedSegment, PlacementError, PlacementMasks, check_with_verifier,  # noqa: E402
                        ignore_clicks, join_adjacent, place_segments, snap_to_frame)
import cut_render  # noqa: E402
from cut_render import cut_audio, frame_counts, render_cut  # noqa: E402
from cut_settings import (ENDING_TAIL_AFTER_WORD_SECONDS, FADE_SECONDS, LOOSE_LEAD_BEFORE_VOICE_SECONDS,  # noqa: E402
                          LOOSE_TAIL_AFTER_WORD_SECONDS, MIN_LEAD_BEFORE_VOICE_SECONDS, SLOWEST_REEL_FRAMES_PER_SECOND,
                          TIGHT_LEAD_BEFORE_VOICE_SECONDS, TIGHT_TAIL_AFTER_WORD_SECONDS)
from thresholds import MIN_END_TAIL_SECONDS  # noqa: E402
from cut_words import TranscriptionError, Word, load_precise_words, remap_words, to_json_items  # noqa: E402
from fillers import fillers_inside, find_fillers  # noqa: E402
from media_probe import MediaError, parse_probe, probe  # noqa: E402
from segment_requests import RequestError, TextRequest, TimeRequest, normalize_token, resolve, resolve_all  # noqa: E402
from thresholds import FFMPEG, FFPROBE  # noqa: E402
from voice_analysis import analyze, load_mono  # noqa: E402

use_utf8_output()

PROGRAM = os.path.join(CUTTING_FOLDER, "cut.py")
ATTACH_PROGRAM = os.path.join(CUTTING_FOLDER, "attach_cuts.py")
FILLERS_PROGRAM = os.path.join(CUTTING_FOLDER, "find_fillers.py")
ENGINE_FOLDER = os.path.join(cutting_paths.REPO_FOLDER, "styles", "kinetic")
RAW_FOLDER = os.path.join(cutting_paths.REPO_FOLDER, "2 Raw")
RAW_EXEN6302 = os.path.join(RAW_FOLDER, "EXEN6302.MP4")
RAW_IMG_4554 = os.path.join(RAW_FOLDER, "IMG_4554.MOV")
WINDOW = 0.01
FPS = 30
SAMPLE_RATE = 48000
# El crudo sintético: cada «palabra» es un tono de 300 Hz (banda de la voz) con armónicos; entre medio, ruido suave.
SYNTHETIC_WORDS = [("Hola,", 0.50, 0.90), ("soy", 1.10, 1.40), ("Guido.", 1.60, 2.10),
                   ("Eh", 3.00, 3.30),
                   ("Hola,", 4.50, 4.90), ("soy", 5.10, 5.40), ("Guido", 5.60, 6.00), ("y", 6.20, 6.35),
                   ("enseño", 6.55, 7.10), ("IA.", 7.50, 8.00)]
SYNTHETIC_SECONDS = 9.0
# Voz que el «modelo» no escribió (una muletilla) entre «enseño» e «IA.»
UNTRANSCRIBED_VOICE = (7.20, 7.36)
# Source excerpts for the account introduction, selected by text.
V7_REQUESTS = [("¿Te imaginas", "artificial?"), ("Hola, soy Guido", "potenciar tu trabajo."), ("Vamos a ver", "productivo,"),
               ("hacer más", "descubrir"), ("nuevas formas", "trabajar."), ("No importa", "técnicos."),
               ("La idea", "profesión."), ("Así que", "seguime.")]
_cache = {}


class Skipped(unittest.SkipTest):
    """La prueba no se puede correr en esta compu (falta un crudo real): se informa, no se cuenta como falla."""


def _run(program, *arguments, environment=None):
    env = dict(os.environ, CUT_AGENT="1", **(environment or {}))
    env.pop("PYTHONIOENCODING", None)   # como lo corre Claude: salida por un pipe, sin forzar la codificación
    return subprocess.run([sys.executable, program, *arguments], capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, env=env)


def _mask(total_seconds, ranges):
    mask = [False] * int(round(total_seconds / WINDOW))
    for start, end in ranges:
        for index in range(int(round(start / WINDOW)), int(round(end / WINDOW))):
            mask[index] = True
    return mask


def _words(items):
    return [Word(text, start, end, 0.95) for text, start, end in items]


def _kinetic_engine():
    """Los módulos del motor kinético que leen la lista de cortes (render y transcript), para probar el contrato."""
    if ENGINE_FOLDER not in sys.path:
        sys.path.insert(0, ENGINE_FOLDER)
    import render
    import transcript
    return render, transcript


def _synthetic_audio():
    times = np.arange(int(SYNTHETIC_SECONDS * SAMPLE_RATE)) / SAMPLE_RATE
    generator = np.random.default_rng(7)
    audio = generator.normal(0, 0.0008, len(times))   # el ruido de la habitación (≈ -62 dBFS)
    for _, start, end in SYNTHETIC_WORDS + [("", *UNTRANSCRIBED_VOICE)]:
        inside = (times >= start) & (times < end)
        tone = sum(np.sin(2 * np.pi * 300 * harmonic * times[inside]) / harmonic for harmonic in (1, 2, 3))
        audio[inside] += 0.2 * tone
    return audio.astype(np.float32)


def _synthetic_project(folder):
    """Un crudo sintético (video de prueba 1080×1920 a 30 fps + audio) y su transcripción «precisa»."""
    raw = os.path.join(folder, "crudos", "PRUEBA.mp4")
    os.makedirs(os.path.dirname(raw))
    audio_path = os.path.join(folder, "audio.raw")
    _synthetic_audio().tofile(audio_path)
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=1080x1920:rate={FPS}",
                    "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", audio_path, "-t", str(SYNTHETIC_SECONDS),
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", raw], check=True)
    project = os.path.join(folder, "proyecto")
    os.makedirs(project)
    words_path = os.path.join(project, "PRUEBA.words.json")
    with open(words_path, "w", encoding="utf-8") as words_file:
        json.dump([{"word": text, "start": start, "end": end, "conf": 0.95} for text, start, end in SYNTHETIC_WORDS],
                  words_file, ensure_ascii=False)
    return raw, project, words_path


def _require(path):
    if not os.path.exists(path):
        raise Skipped(f"no está «{os.path.relpath(path, cutting_paths.REPO_FOLDER)}» en esta compu")


# ── Tramos por texto ────────────────────────────────────────────────────────────

def test_text_is_compared_without_case_accents_or_punctuation():
    assert normalize_token("¿Te") == "te" and normalize_token("MÁS") == "mas" and normalize_token("trabajo.") == "trabajo"


def test_a_tramo_by_text_finds_its_first_and_last_word():
    words = _words(SYNTHETIC_WORDS)
    resolved = resolve(words, TextRequest("hola soy guido y", "ia"))
    assert (resolved.first_index, resolved.last_index) == (4, 9)


def test_an_ambiguous_start_lists_every_occurrence_and_the_selector_picks_one():
    words = _words(SYNTHETIC_WORDS)
    try:
        resolve(words, TextRequest("Hola, soy", "Guido"))
        raise AssertionError("tenía que avisar que «Hola, soy» aparece dos veces")
    except RequestError as error:
        message = str(error)
    assert "aparece 2 veces" in message and "[1] 0,50 s" in message and "[2] 4,50 s" in message, message
    second = resolve(words, TextRequest("Hola, soy [2]", "Guido"))
    assert (second.first_index, second.last_index) == (4, 6)


def test_the_end_is_searched_from_the_start_of_the_tramo():
    words = _words(SYNTHETIC_WORDS)
    resolved = resolve(words, TextRequest("Hola, soy [2]", "soy"))
    assert (resolved.first_index, resolved.last_index) == (4, 5)
    try:
        resolve(words, TextRequest("enseño", "Hola"))
        raise AssertionError("«Hola» no está después de «enseño»")
    except RequestError as error:
        assert "después del principio del tramo" in str(error)


def test_every_wrong_tramo_is_reported_at_once():
    words = _words(SYNTHETIC_WORDS)
    try:
        resolve_all(words, [TextRequest("chau", "IA."), TimeRequest(5.0, 4.0)])
        raise AssertionError("tenía que fallar")
    except RequestError as error:
        lines = str(error).split("\n")
    assert len(lines) == 2 and lines[0].startswith("tramo 1") and lines[1].startswith("tramo 2"), lines


# ── Dónde va cada corte ─────────────────────────────────────────────────────────

def _masks(sound_ranges, speech_ranges=None, total=SYNTHETIC_SECONDS):
    return PlacementMasks(_mask(total, sound_ranges), _mask(total, speech_ranges if speech_ranges is not None else sound_ranges))


class _ProbeHearingVoice:
    """A fake verifier check (cut_points' own border: VerifierProbe) that hears the voice until voice_until after an
    end and from voice_from before a start, even when the masks already say silence."""

    def __init__(self, voice_from=None, voice_until=None):
        self.voice_from, self.voice_until = voice_from, voice_until
        self.asked = []

    def problem(self, cut, is_start):
        self.asked.append((round(cut, 4), is_start))
        if is_start and self.voice_from is not None and cut > self.voice_from:
            return "arranca con la voz sonando"
        if not is_start and self.voice_until is not None and cut < self.voice_until:
            return "la palabra todavía suena"
        return None


# The voice of each «word» starts 0.05 s after its start, as in the precise transcription (ONSET_LEAD_SECONDS)
SYNTHETIC_MASKS_RANGES = [(start + 0.05, end) for _, start, end in SYNTHETIC_WORDS]
FRAME = 1 / FPS


def test_by_default_the_cut_is_tight_just_before_the_voice_and_just_after_the_last_word():
    # Guido, 03/12/2026: «los cortes podrían ser más al ras»
    words = _words(SYNTHETIC_WORDS)
    masks = _masks(SYNTHETIC_MASKS_RANGES)
    placed = place_segments(words, resolve_all(words, [TextRequest("Hola, soy [1]", "Guido."),
                                                       TextRequest("Hola, soy [2]", "IA.")]), masks, FPS, SYNTHETIC_SECONDS)
    first, last = placed
    voice = 0.55
    assert voice - TIGHT_LEAD_BEFORE_VOICE_SECONDS - FRAME - 1e-6 <= first.start <= voice - TIGHT_LEAD_BEFORE_VOICE_SECONDS + 1e-6
    assert abs(first.lead - (voice - first.start)) < 1e-9 and first.lead < 0.09, first
    assert TIGHT_TAIL_AFTER_WORD_SECONDS - 1e-6 <= first.tail <= TIGHT_TAIL_AFTER_WORD_SECONDS + FRAME + 1e-6, first
    # The last segment is the end of the video: the verifier's minimum plus the margin that survives frame rounding
    assert ENDING_TAIL_AFTER_WORD_SECONDS - 1e-6 <= last.tail <= ENDING_TAIL_AFTER_WORD_SECONDS + FRAME + 1e-6, last
    for segment in placed:
        assert segment.aligned and abs(segment.start * FPS - round(segment.start * FPS)) < 1e-6, "el borde va en un cuadro"


def test_a_recording_that_starts_on_the_first_word_preserves_its_start():
    words = _words([("No", 0.0, 0.15), ("empieces", 0.16, 0.56)])
    for onset in (0.0, 0.02):
        try:
            placed = place_segments(words, resolve_all(words, [TextRequest("No", "empieces")]),
                                    _masks([(onset, 0.56)], total=2.4), FPS, 2.4)
        except PlacementError as error:
            raise AssertionError(f"ERROR: el borde original se rechazó ({error}). POR QUÉ: no existe audio anterior "
                                 "que se pueda cortar. CÓMO: conservá el inicio del crudo en cutting/cut_points.py.") from error
        assert placed[0].start == 0 and placed[0].aligned and placed[0].lead == onset, (
            "ERROR: se perdió el inicio de la grabación. POR QUÉ: puede desaparecer una negación. "
            "CÓMO: revisá el primer borde en cutting/cut_points.py.")


def test_the_original_attack_keeps_all_samples_and_edited_joins_still_fade():
    samples = np.ones((SAMPLE_RATE, 2), np.float32)
    joined = cut_audio(samples, SAMPLE_RATE, [[0, 0.5], [0.6, 0.9]])
    fade = round(FADE_SECONDS * SAMPLE_RATE)
    assert np.array_equal(joined[:fade], samples[:fade]), (
        "ERROR: el inicio del crudo se atenúa sin haberlo recortado. POR QUÉ: se come el ataque de la voz. "
        "CÓMO: revisá el primer fundido en cutting/cut_render.py.")
    join = SAMPLE_RATE // 2
    assert np.all(joined[[join - 1, join, -1]] == 0), (
        "ERROR: faltan fundidos en los cortes reales. POR QUÉ: se puede oír un clic en la unión. "
        "CÓMO: conservá las rampas de cutting/cut_render.py.")


def _numbered_raw(folder):
    """4 s at 30 frames per second: the gray of each frame tells which one it is."""
    path = os.path.join(folder, "numbered.mp4")
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"color=black:s=64x64:r={FPS}:d=4",
                    "-f", "lavfi", "-i", "sine=duration=4", "-vf", "format=yuv420p,geq=lum='16+N':cb=128:cr=128",
                    "-c:v", "libx264", "-qp", "0", "-c:a", "aac", path], check=True)
    return path


def _grays(path):
    data = subprocess.check_output([FFMPEG, "-v", "error", "-i", path, "-vf", "extractplanes=y", "-f", "rawvideo", "-"])
    return np.frombuffer(data, np.uint8).reshape(-1, 64, 64).mean(axis=(1, 2))


def test_every_piece_keeps_its_frames_and_its_place_and_opens_fast():
    segments = [(2.0, 3.8), (0.0, 0.5), (1.0, 1.2), (0.5, 0.9), (3.0, 3.3), (2.0, 2.5)]
    with tempfile.TemporaryDirectory() as folder:
        done = []
        output = os.path.join(folder, "cut.mp4")
        render_cut(probe(_numbered_raw(folder)), segments, output, on_segment=lambda *step: done.append(step))
        expected = [16 + round(start * FPS) + index for (start, _), count in zip(segments, frame_counts(segments, FPS))
                    for index in range(count)]
        grays = _grays(output)
        packets = subprocess.check_output([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                           "packet=pts_time,flags", "-of", "json", output])
    assert len(grays) == len(expected) and np.abs(grays - expected).max() <= 1, (
        "ERROR: un tramo del corte cambió de cuadros o de lugar. POR QUÉ: la imagen se corre respecto de la voz. "
        f"CÓMO: revisá render_cut en cutting/cut_render.py. Salió {grays.round()}, va {expected}.")
    assert done == [(number, len(segments)) for number in range(1, len(segments) + 1)], done
    keys = sorted(float(packet["pts_time"]) for packet in json.loads(packets)["packets"] if "K" in packet["flags"])
    gap = max(after - before for before, after in zip(keys, keys[1:]))
    assert gap <= 1.05, (
        f"ERROR: hay {gap:.1f} s sin un cuadro completo. POR QUÉ: el render abre el corte en muchos puntos a la vez y "
        "cada uno tiene que decodificar desde el cuadro completo anterior. "
        "CÓMO: conservá un cuadro completo por segundo en cutting/cut_render.py.")


def test_moving_one_cut_encodes_only_that_piece_again():
    segments = [(0.0, 0.5), (1.0, 1.5), (2.0, 2.5)]
    encoded, encode = [], cut_render._encode_segment
    previous = os.environ.get("EKIA_RENDER_CACHE")
    with tempfile.TemporaryDirectory() as folder:
        os.environ["EKIA_RENDER_CACHE"] = os.path.join(folder, "cache")
        cut_render._encode_segment = lambda media, start, *rest: (encoded.append(start), encode(media, start, *rest))
        try:
            media = probe(_numbered_raw(folder))
            output = os.path.join(folder, "cut.mp4")
            render_cut(media, segments, output)
            assert sorted(encoded) == [0.0, 1.0, 2.0], encoded
            encoded.clear()
            render_cut(media, [segments[0], (1.1, 1.5), segments[2]], output)
            grays = _grays(output)
        finally:
            cut_render._encode_segment = encode
            if previous is None:
                os.environ.pop("EKIA_RENDER_CACHE")
            else:
                os.environ["EKIA_RENDER_CACHE"] = previous
    assert encoded == [1.1], (
        f"ERROR: al correr un corte se volvieron a codificar los tramos desde {encoded}. POR QUÉ: cada ajuste cuesta "
        "como el corte entero. CÓMO: revisá la clave de cada tramo en cutting/cut_render.py.")
    expected = [16 + first + index for first, count in ((0, 15), (33, 12), (60, 15)) for index in range(count)]
    assert np.abs(grays - expected).max() <= 1, grays


def test_the_end_of_the_video_keeps_the_verifier_minimum_after_rounding_to_frames_and_to_the_transcription():
    # Reel «skill» (03/12/2026): exactly 0.15 s after the last word became 0.149 s after join_clips.py (60 fps) and the
    # kinetic render (25 fps). Codex on PR #40: the cut's transcription is rounded to two decimals, so a segment from
    # 0.533333 s with the last word until 1.20 s and the end at 1.35 s left 0.146667 s in the output.
    words = _words([("Hola,", 0.60, 0.90), ("chau.", 0.95, 1.20)])
    masks = _masks([(0.60, 0.90), (0.95, 1.20)], total=3.0)
    placed = place_segments(words, resolve_all(words, [TextRequest("Hola,", "chau.")]), masks, FPS, 3.0)
    segment = placed[0]
    assert abs(segment.start - 16 / FPS) < 1e-6, segment
    output_words = to_json_items(remap_words(words, [(segment.start, segment.end)]))
    last_end = output_words[-1]["end"]
    duration = segment.end - segment.start
    assert duration - last_end >= MIN_END_TAIL_SECONDS + 1 / SLOWEST_REEL_FRAMES_PER_SECOND - 1e-6, (duration, last_end)
    # Worst case on the way to the reel: one frame lost when the clips are joined and one more when it is rendered
    joined = math.floor(duration * 60 + 1e-9) / 60
    rendered = math.floor(joined * SLOWEST_REEL_FRAMES_PER_SECOND + 1e-9) / SLOWEST_REEL_FRAMES_PER_SECOND
    assert rendered - last_end >= MIN_END_TAIL_SECONDS, (rendered, last_end)
    # With the raw going on sooner (another word 0.24 s later) it still keeps the minimum plus one frame at 25 fps
    close = _words([("chau.", 0.95, 1.20), ("y", 1.44, 1.60)])
    close_placed = place_segments(close, resolve_all(close, [TextRequest("chau.", "chau.")]),
                                  _masks([(0.95, 1.20), (1.44, 1.60)], total=3.0), FPS, 3.0)
    assert close_placed[0].tail >= MIN_END_TAIL_SECONDS + 1 / SLOWEST_REEL_FRAMES_PER_SECOND - 1e-6, close_placed[0]


def test_a_clip_that_continues_in_the_reel_ends_tight_too():
    words = _words(SYNTHETIC_WORDS)
    placed = place_segments(words, resolve_all(words, [TextRequest("Hola, soy [2]", "IA.")]), _masks(SYNTHETIC_MASKS_RANGES),
                            FPS, SYNTHETIC_SECONDS, CutAir(ending_air=False))
    assert TIGHT_TAIL_AFTER_WORD_SECONDS - 1e-6 <= placed[0].tail <= TIGHT_TAIL_AFTER_WORD_SECONDS + FRAME + 1e-6, placed[0]


def test_the_loose_option_gives_back_the_air_of_before():
    words = _words(SYNTHETIC_WORDS)
    loose = CutAir(LOOSE_LEAD_BEFORE_VOICE_SECONDS, LOOSE_TAIL_AFTER_WORD_SECONDS, mode="suelto")
    placed = place_segments(words, resolve_all(words, [TextRequest("Hola, soy [1]", "Guido.")]), _masks(SYNTHETIC_MASKS_RANGES),
                            FPS, SYNTHETIC_SECONDS, loose)
    segment = placed[0]
    # The old air: 0.05 s before the start of the word (≈ 0.10 s before the voice) and 0.30 s after the last one
    assert 0.45 - FRAME - 1e-6 <= segment.start <= 0.45 + 1e-6, segment
    assert LOOSE_TAIL_AFTER_WORD_SECONDS - 1e-6 <= segment.tail <= LOOSE_TAIL_AFTER_WORD_SECONDS + FRAME + 1e-6, segment
    assert loose.as_dict() == {"modo": "suelto", "antes_de_la_voz": 0.10, "despues_de_la_palabra": 0.30, "aire_del_final": True}


def test_when_the_verifier_still_hears_the_word_the_end_moves_toward_the_silence():
    words = _words([("técnicos.", 1.0, 1.4), ("La", 2.2, 2.5)])
    masks = _masks([(1.05, 1.4), (2.25, 2.5)], total=3.0)
    probe = _ProbeHearingVoice(voice_until=1.4 + 0.18)   # an «s» that fades out 0.18 s after the end
    placed = place_segments(words, resolve_all(words, [TextRequest("técnicos", "técnicos")]), masks, FPS, 3.0,
                            CutAir(ending_air=False), probe)
    end = placed[0].end
    assert 1.58 - 1e-6 <= end <= 1.58 + FRAME + 1e-6, (end, probe.asked)
    assert abs(end * FPS - round(end * FPS)) < 1e-6
    assert all(cut <= end + 1e-6 for cut, is_start in probe.asked if not is_start), "se corre lo justo, no más"


def test_when_the_verifier_hears_voice_at_the_start_it_moves_earlier_without_cutting_anything_before():
    words = _words([("antes", 0.2, 0.6), ("vamos", 1.5, 1.9)])
    masks = _masks([(0.2, 0.6), (1.55, 1.9)], total=3.0)
    probe = _ProbeHearingVoice(voice_from=1.55 - 0.12)   # a soft consonant 0.12 s before the measured voice
    placed = place_segments(words, resolve_all(words, [TextRequest("vamos", "vamos")]), masks, FPS, 3.0,
                            probe=probe)
    start = placed[0].start
    assert 1.43 - FRAME - 1e-6 <= start <= 1.43 + 1e-6 and start > 0.6, (start, probe.asked)


def test_the_tramo_starts_just_before_the_first_word_and_ends_with_air_after_the_last():
    words = _words(SYNTHETIC_WORDS)
    masks = _masks(SYNTHETIC_MASKS_RANGES)
    placed = place_segments(words, resolve_all(words, [TextRequest("Hola, soy [2]", "IA.")]), masks, FPS, SYNTHETIC_SECONDS)
    segment = placed[0]
    # Never after the start of the word nor closer than 0.04 s to the voice
    assert segment.start <= 4.50 + 1e-6 and segment.lead >= MIN_LEAD_BEFORE_VOICE_SECONDS - 1e-6
    assert segment.tail >= TIGHT_TAIL_AFTER_WORD_SECONDS - 1e-6 and segment.aligned
    assert abs(segment.start * FPS - round(segment.start * FPS)) < 1e-6, "el borde va en un cuadro del video"


def test_the_end_stops_before_whatever_sounds_next_in_the_raw():
    words = _words([("uno", 1.0, 1.4), ("dos", 1.62, 2.0)])
    masks = _masks([(1.05, 1.4), (1.62, 2.0)], total=3.0)
    placed = place_segments(words, resolve_all(words, [TextRequest("uno", "uno")]), masks, FPS, 3.0)
    assert 1.4 + 0.03 <= placed[0].end <= 1.62 - 0.02 + 1e-6, placed[0]


def test_a_breath_after_the_word_is_left_out_but_a_click_is_not_a_reason_to_cut_short():
    words = _words([("artificial?", 1.0, 1.6), ("Hola", 2.6, 2.9)])
    breath = (2.0, 2.5)
    click = (1.7, 1.72)
    masks = ignore_clicks(PlacementMasks(_mask(3.5, [(1.0, 1.6), click, breath, (2.65, 2.9)]),
                                         _mask(3.5, [(1.0, 1.6), click, (2.65, 2.9)])))
    placed = place_segments(words, resolve_all(words, [TextRequest("artificial", "artificial")]), masks, FPS, 3.5)
    assert placed[0].end <= breath[0] - 0.02 + 1e-6 and placed[0].tail >= TIGHT_TAIL_AFTER_WORD_SECONDS - 1e-6, placed[0]
    loose = place_segments(words, resolve_all(words, [TextRequest("artificial", "artificial")]), masks, FPS, 3.5,
                           CutAir(LOOSE_LEAD_BEFORE_VOICE_SECONDS, LOOSE_TAIL_AFTER_WORD_SECONDS))
    assert loose[0].end <= breath[0] - 0.02 + 1e-6 and loose[0].tail >= LOOSE_TAIL_AFTER_WORD_SECONDS - 1e-6, loose[0]


def test_voice_the_model_did_not_write_before_the_word_moves_the_start_after_it():
    words = _words([("bueno", 1.0, 1.3), ("vamos", 2.0, 2.4)])
    masks = _masks([(1.0, 1.3), (1.6, 1.9), (2.05, 2.4)], total=3.0)   # un «eh» sin transcribir en 1,6–1,9 s
    placed = place_segments(words, resolve_all(words, [TextRequest("vamos", "vamos")]), masks, FPS, 3.0)
    assert placed[0].start >= 1.9 + 0.02 - 1e-6, placed[0]


def test_words_glued_together_cannot_be_split_and_nothing_is_cut():
    words = _words([("hola", 1.0, 1.4), ("che", 1.41, 1.8)])
    masks = _masks([(1.0, 1.8)], total=3.0)
    try:
        place_segments(words, resolve_all(words, [TextRequest("che", "che")]), masks, FPS, 3.0)
        raise AssertionError("no hay silencio entre «hola» y «che»")
    except PlacementError as error:
        assert "arranca pegada" in str(error)


def test_snapping_prefers_the_frame_on_the_safe_side():
    assert snap_to_frame(1.01, 30, 0.9, 1.05, prefer_earlier=True) == (1.0, True)
    assert snap_to_frame(1.01, 30, 1.005, 1.05, prefer_earlier=True) == (31 / 30, True)
    value, aligned = snap_to_frame(1.01, 30, 1.005, 1.02, prefer_earlier=True)
    assert value == 1.01 and not aligned


def test_consecutive_tramos_that_overlap_are_joined_in_the_silence_but_a_repeat_is_kept():
    first = PlacedSegment(1.0, 2.4, TextRequest("a", "b"), 0, 3, 0.05, 0.3)
    second = PlacedSegment(2.3, 3.0, TextRequest("c", "d"), 4, 6, 0.05, 0.3)
    cold_open = PlacedSegment(1.0, 2.4, TextRequest("a", "b"), 0, 3, 0.05, 0.3)
    joined = join_adjacent([first, second, cold_open])
    assert joined[0].end == 2.3 and abs(joined[0].tail - 0.2) < 1e-9
    assert joined[1] == second and joined[2] == cold_open


def test_a_time_request_that_cuts_a_word_is_stopped_by_the_verifier_check():
    with tempfile.TemporaryDirectory() as folder:
        raw, _, words_path = _synthetic_project(folder)
        analysis = analyze(load_mono(raw))
        words = load_precise_words(words_path)
        placed = place_segments(words, resolve_all(words, [TimeRequest(0.4, 1.15)]), None, FPS, SYNTHETIC_SECONDS)
        try:
            check_with_verifier(analysis, words, placed)
            raise AssertionError("el corte en 1,15 s cae en mitad de «soy»")
        except PlacementError as error:
            assert "soy" in str(error)


# ── Transcripción del corte (T6) y muletillas (C2) ──────────────────────────────

def test_the_cut_transcription_is_remapped_without_transcribing_again_even_for_a_repeated_tramo():
    words = _words(SYNTHETIC_WORDS)
    segments = [[4.4, 6.1], [0.4, 2.2], [4.4, 6.1]]
    remapped = remap_words(words, segments)
    texts = [word.text for word in remapped]
    assert texts == ["Hola,", "soy", "Guido", "Hola,", "soy", "Guido.", "Hola,", "soy", "Guido"], texts
    assert abs(remapped[0].start - 0.10) < 1e-9 and abs(remapped[3].start - (1.7 + 0.1)) < 1e-9
    assert abs(remapped[6].start - (1.7 + 1.8 + 0.1)) < 1e-9


def test_the_kit_transcription_is_rejected_because_it_invents_word_ends():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "crudo.words.json")
        with open(path, "w", encoding="utf-8") as words_file:
            json.dump([{"word": "hola", "start": 0.1, "end": 0.5}], words_file)
        try:
            load_precise_words(path)
            raise AssertionError("sin «conf» no es la transcripción precisa")
        except TranscriptionError as error:
            assert "transcription/transcribe.py" in str(error)


def test_voice_between_two_words_is_listed_as_a_possible_filler():
    words = _words([("vamos", 1.0, 1.3), ("a", 1.8, 1.9), ("ver", 2.0, 2.3)])
    speech = _mask(3.0, [(1.0, 1.3), (1.45, 1.62), (1.8, 1.9), (2.0, 2.3)])
    fillers = find_fillers(words, speech)
    assert len(fillers) == 1 and fillers[0].before_index == 0
    assert abs(fillers[0].start - 1.45) < 1e-9 and abs(fillers[0].end - 1.62) < 1e-9
    inside = fillers_inside(fillers, [PlacedSegment(0.9, 2.6, None), PlacedSegment(1.5, 2.6, None)])
    assert inside == [(1, fillers[0])]


# ── Audio, video y lista ────────────────────────────────────────────────────────

def test_each_tramo_gets_a_short_fade_and_keeps_its_exact_length():
    samples = np.ones((48000 * 2, 2), np.float32)
    joined = cut_audio(samples, 48000, [[0.5, 1.0], [1.2, 1.7]])
    fade = int(round(FADE_SECONDS * 48000))
    assert joined.shape == (48000, 2)
    assert joined[0, 0] == 0 and joined[24000, 0] == 0 and joined[23999, 0] == 0
    assert joined[fade + 10, 0] == 1 and joined[12000, 1] == 1


def test_video_frames_are_counted_on_the_cut_timeline_so_audio_and_video_never_drift():
    segments = [[0.0, 1.01], [2.0, 3.01], [4.0, 5.01], [6.0, 7.01]]
    counts = frame_counts(segments, 30)
    assert sum(counts) == round(4.04 * 30) and counts == [30, 31, 30, 30], counts


def test_the_probe_skips_the_spatial_audio_track_and_detects_hdr():
    data = {"streams": [{"index": 0, "codec_type": "video", "codec_name": "hevc", "r_frame_rate": "120/1",
                         "color_transfer": "arib-std-b67", "color_space": "bt2020nc"},
                        {"index": 1, "codec_type": "audio", "channels": 4},
                        {"index": 2, "codec_type": "audio", "codec_name": "aac", "channels": 2, "sample_rate": "48000"}],
            "format": {"duration": "10.0"}}
    media = parse_probe("crudo.MOV", data)
    assert media.audio_index == 2 and media.is_hdr and media.frames_per_second == Fraction(60)
    try:
        parse_probe("x.mp4", {"streams": [data["streams"][0], data["streams"][1]], "format": {}})
        raise AssertionError("sin audio legible no se puede cortar")
    except MediaError as error:
        assert "audio" in str(error)


def test_paths_in_the_list_are_relative_with_forward_slashes():
    base = os.path.abspath(os.sep)
    target = os.path.join(base, "repo", "2 Raw", "clip.MP4")
    folder = os.path.join(base, "repo", "3 Edited", "clip")
    assert relative_path(target, folder) == "../../2 Raw/clip.MP4"
    rebased = rebase_cuts_manifest({"fuente": "../../2 Raw/clip.MP4", "transcripcion_fuente": "clip.words.json"},
                                   folder, os.path.join(folder, "versiones"))
    assert rebased == {"fuente": "../../../2 Raw/clip.MP4", "transcripcion_fuente": "../clip.words.json"}


def test_a_reel_on_another_windows_drive_keeps_the_whole_path_to_the_raw():
    # La lista la reescriben igual el corte y el motor (reel_contracts.rebase_cuts_manifest): antes, el motor fallaba
    # con un ValueError de os.path.relpath si el reel quedaba en otra unidad
    if os.name != "nt":
        raise Skipped("las unidades de disco son de Windows")
    rebased = rebase_cuts_manifest({"fuente": "../../2 Raw/clip.MP4", "transcripcion_fuente": "clip.words.json"},
                                   "C:\\repo\\3 Edited\\clip", "D:\\entregas")
    assert rebased == {"fuente": "C:/repo/2 Raw/clip.MP4",
                       "transcripcion_fuente": "C:/repo/3 Edited/clip/clip.words.json"}, rebased


# ── Lo que marcó la revisión del PR #5 ─────────────────────────────────────────

def test_a_name_that_would_overwrite_the_raw_transcription_is_refused_even_with_force():
    with tempfile.TemporaryDirectory() as folder:
        raw, project, words_path = _synthetic_project(folder)
        with open(words_path, "rb") as words_file:
            before = words_file.read()
        result = _run(PROGRAM, raw, "--salida", project, "--nombre", "PRUEBA", "--force", "--tramo", "Hola, soy [2]", "IA.")
        with open(words_path, "rb") as words_file:
            after = words_file.read()
        written = sorted(os.listdir(project))
    assert result.returncode == 2 and "pisaría su entrada" in result.stderr, result.stderr
    assert after == before and written == ["PRUEBA.words.json"], written


def test_attaching_a_cut_to_itself_is_refused():
    with tempfile.TemporaryDirectory() as folder:
        raw, project, _ = _synthetic_project(folder)
        video = json.loads(_run(PROGRAM, raw, "--salida", project, "--tramo", "Hola, soy [2]", "IA.", "--json").stdout)["salidas"]["video"]
        with open(video[:-len(".mp4")] + ".cuts.json", "rb") as list_file:
            before = list_file.read()
        result = _run(ATTACH_PROGRAM, video, "--corte", video)
        with open(video[:-len(".mp4")] + ".cuts.json", "rb") as list_file:
            after = list_file.read()
    assert result.returncode == 2 and "el mismo archivo" in result.stderr and after == before, result.stderr


def test_a_failure_after_rendering_leaves_the_previous_cut_and_its_list_untouched():
    import io as text_io
    import cut
    from terminal_report import Reporter
    with tempfile.TemporaryDirectory() as folder:
        raw, project, _ = _synthetic_project(folder)
        first = _run(PROGRAM, raw, "--salida", project, "--tramo", "Hola, soy [1]", "Guido.", "--json")
        outputs = json.loads(first.stdout)["salidas"]
        before = {key: open(path, "rb").read() for key, path in outputs.items()}
        options = cut.build_parser().parse_args([raw, "--salida", project, "--force", "--tramo", "Hola, soy [2]", "IA."])
        reporter = Reporter(text_io.StringIO(), force_plain=True)
        paths = cut.resolve_paths(options)
        plan = cut.build_plan(paths, options, reporter)
        plan.duration += 1.0          # el video armado no va a durar lo esperado: falla después de renderizar
        try:
            cut.render_plan(plan, paths, options, reporter, plain_progress=False)
            raise AssertionError("tenía que fallar el control de duración")
        except cut.RenderError:
            pass
        after = {key: open(path, "rb").read() for key, path in outputs.items()}
        leftovers = [name for name in os.listdir(project) if name.startswith(".")]
    assert first.returncode == 0
    assert after == before, "el corte anterior y su lista quedan como estaban"
    assert not leftovers, leftovers


def test_a_glossary_replacement_with_spaces_is_found_word_by_word():
    words = _words([("pedirle", 0.0, 0.3), ("a", 0.35, 0.4), ("la IA", 0.45, 0.9), ("que", 1.0, 1.2), ("hoy", 1.3, 1.5)])
    first = resolve(words, TextRequest("la IA", "hoy"))
    second = resolve(words, TextRequest("a la", "IA que"))
    assert (first.first_index, first.last_index) == (2, 4)
    assert (second.first_index, second.last_index) == (1, 3)


def test_overlapping_tramos_by_time_keep_the_repeated_part():
    requests = [TimeRequest(0.0, 5.0), TimeRequest(3.0, 8.0)]
    placed = join_adjacent(place_segments([], resolve_all([], requests), None, FPS, 10.0))
    assert [(segment.start, segment.end) for segment in placed] == [(0.0, 5.0), (3.0, 8.0)], placed


def test_a_tramo_never_starts_inside_the_breath_before_its_first_word():
    words = _words([("antes", 1.0, 1.30), ("dale", 2.0, 2.4)])
    breath = (1.70, 1.99)
    masks = PlacementMasks(_mask(3.0, [(1.0, 1.30), breath, (2.0, 2.4)]), _mask(3.0, [(1.0, 1.30), (2.0, 2.4)]))
    placed = place_segments(words, resolve_all(words, [TextRequest("dale", "dale")]), masks, FPS, 3.0)
    start = placed[0].start
    assert 1.30 < start <= breath[0] + 1e-9, start
    assert abs(start * FPS - round(start * FPS)) < 1e-6
    glued = PlacementMasks(_mask(3.0, [(1.0, 2.4)]), _mask(3.0, [(1.0, 1.30), (2.0, 2.4)]))
    try:
        place_segments(words, resolve_all(words, [TextRequest("dale", "dale")]), glued, FPS, 3.0)
        raise AssertionError("sin silencio entre «antes» y «dale» no se puede empezar el tramo")
    except PlacementError as error:
        assert "no hay silencio" in str(error), str(error)


def test_a_tramo_whose_word_keeps_sounding_until_there_is_no_room_is_rejected():
    # Codex en el PR 5: sin silencio antes del final, el fin quedaba adentro de lo que suena y el verificador lo dejaba
    # pasar (la transcripción ya tenía 0,30 s de aire).
    words = _words([("final", 0.6, 1.0)])
    masks = PlacementMasks(_mask(2.0, [(0.6, 2.0)]), _mask(2.0, [(0.6, 1.0)]))
    try:
        place_segments(words, resolve_all(words, [TextRequest("final", "final")]), masks, FPS, 2.0)
        raise AssertionError("no hay silencio después de «final»")
    except PlacementError as error:
        assert "sigue sonando" in str(error), str(error)


def test_a_time_request_outside_the_raw_is_rejected():
    # Codex en el PR 5: «--tiempos 10 12» con un crudo de 9 s quedaba como [10, 9].
    for request in (TimeRequest(10.0, 12.0), TimeRequest(9.0, 9.5)):
        try:
            place_segments([], resolve_all([], [request]), None, FPS, 9.0)
            raise AssertionError(f"{request.describe()} está fuera de un crudo de 9 s")
        except PlacementError as error:
            assert "dura 9" in str(error), str(error)
    placed = place_segments([], resolve_all([], [TimeRequest(8.0, 12.0)]), None, FPS, 9.0)
    assert placed[0].end <= 9.0 and placed[0].end > placed[0].start, placed[0]


def test_a_short_tail_at_the_natural_end_is_not_cut_before_the_last_syllable():
    words = _words([("Esto.", 2.08, 2.16)])
    masks = _masks([(2.08, 2.17), (2.23, 2.27)], total=2.4)
    try:
        last = place_segments(words, resolve_all(words, [TextRequest("Esto", "Esto")]), masks, FPS, 2.4)[0]
    except PlacementError as error:
        raise AssertionError(f"ERROR: no se conservó el final natural ({error}). POR QUÉ: la última sílaba "
                             "tiene dos pulsos. CÓMO: revisá place_end en cutting/cut_points.py.") from error
    assert last.end == 2.4 and last.aligned, (
        "ERROR: se recortó una cola corta ya completa. POR QUÉ: puede perderse la última sílaba. "
        "CÓMO: revisá el límite del archivo en cutting/cut_points.py.")
    for source_words, ending, sounds in [
            (words, 2.28, [(2.08, 2.16)]),
            (words, 2.40, [(2.08, 2.17), (2.23, 2.40)]),
            (words + _words([("Sigue", 2.23, 2.35)]), 2.40, [(2.08, 2.17), (2.23, 2.35)])]:
        try:
            place_segments(source_words, resolve_all(source_words, [TextRequest("Esto", "Esto")]),
                           _masks(sounds, total=ending), FPS, ending)
        except PlacementError:
            continue
        raise AssertionError("ERROR: se aceptó un final sin aire, con sonido o seguido por otra palabra. "
                             "POR QUÉ: se pierde el cierre. CÓMO: mantené los controles en cutting/cut_points.py.")

def test_a_tramo_never_ends_inside_the_tail_of_its_last_word():
    # La misma clase que el principio: una «s» larga que sigue sonando más allá del aire de siempre
    words = _words([("técnicos.", 0.6, 1.0), ("La", 2.0, 2.3)])
    masks = PlacementMasks(_mask(3.0, [(0.6, 1.42), (2.0, 2.3)]), _mask(3.0, [(0.6, 1.0), (2.0, 2.3)]))
    placed = place_segments(words, resolve_all(words, [TextRequest("técnicos", "técnicos")]), masks, FPS, 3.0)
    assert 1.42 <= placed[0].end < 2.0 - 0.02 + 1e-9, placed[0]


# ── Los comandos, de punta a punta ──────────────────────────────────────────────

def test_without_tramos_under_an_agent_it_exits_2_and_names_everything_missing():
    result = _run(PROGRAM, "--json")
    document = json.loads(result.stdout)
    assert result.returncode == 2 and not document["ok"] and document["error"]["code"] == "uso"
    assert "CRUDO" in document["error"]["message"] and "--tramo" in document["error"]["message"]


def test_with_a_person_at_the_terminal_it_asks_for_the_raw_and_the_tramos_and_prints_the_same_command():
    import io
    import cut
    from terminal_report import Reporter
    with tempfile.TemporaryDirectory() as folder:
        raw = os.path.join(folder, "clip.MP4")
        open(raw, "wb").close()
        options = cut.build_parser().parse_args([])
        answers = io.StringIO(f"no-existe.mp4\n{raw}\n3 Edited/clip\n¿Te imaginas\nartificial?\nHola\ntrabajo.\n\n")
        prompts = io.StringIO()
        cut.ask_for_missing(options, Reporter(io.StringIO(), force_plain=True), answers, prompts)
        command = cut.equivalent_command(options)
    assert options.crudo == raw and options.salida == "3 Edited/clip"
    assert options.requests == [TextRequest("¿Te imaginas", "artificial?"), TextRequest("Hola", "trabajo.")]
    assert "Tramo 3, desde qué palabras" in prompts.getvalue(), "pregunta hasta que se deja vacío"
    # POSIX shlex.quote leaves ordinary words bare. Both shells must preserve
    # the exact arguments, including paths with spaces and all requested spans.
    assert shlex.split(command) == ["python", "cutting/cut.py", raw, "--tramo", "¿Te imaginas", "artificial?",
                                    "--tramo", "Hola", "trabajo.", "--salida", "3 Edited/clip"], (
        f"ERROR: el comando no conserva los argumentos ({command}). POR QUÉ: no reproduce el corte. "
        "CÓMO: revisá equivalent_command en cutting/cut.py.")


def test_the_command_cuts_a_synthetic_raw_writes_everything_and_the_verifier_agrees():
    with tempfile.TemporaryDirectory() as folder:
        raw, project, _ = _synthetic_project(folder)
        result = _run(PROGRAM, raw, "--salida", project, "--tramo", "Hola, soy [2]", "IA.", "--tramo", "Hola, soy [1]",
                      "Guido.", "--json")
        document = json.loads(result.stdout)
        outputs = document["salidas"]
        manifest_path, video, words_path = outputs["cuts"], outputs["video"], outputs["words"]
        verified = check_cuts(manifest_path)
        info = probe_video(video)
        cut_words = load_words(words_path)
        ending = find_ending_problems(analyze(load_mono(video)), info["duration"], cut_words)
        with open(manifest_path, encoding="utf-8") as manifest_file:
            manifest = json.load(manifest_file)
        again = _run(PROGRAM, raw, "--salida", project, "--tramo", "Hola, soy [2]", "IA.")
    assert result.returncode == 0 and document["ok"], result.stdout + result.stderr
    assert verified.status == "ok", verified.detail
    assert not ending, ending
    assert abs(info["duration"] - document["duracion"]) < 0.06
    assert [word.text for word in cut_words] == ["Hola,", "soy", "Guido", "y", "enseño", "IA.", "Hola,", "soy", "Guido."]
    assert manifest["fuente"] == "../crudos/PRUEBA.mp4" and manifest["transcripcion_fuente"] == "PRUEBA.words.json"
    assert manifest["pedido"][1] == {"desde": "Hola, soy [1]", "hasta": "Guido."}
    assert manifest["opciones"]["aire"] == {"modo": "al_ras", "antes_de_la_voz": TIGHT_LEAD_BEFORE_VOICE_SECONDS,
                                            "despues_de_la_palabra": TIGHT_TAIL_AFTER_WORD_SECONDS,
                                            "aire_del_final": True}, manifest["opciones"]
    # Tight: between «IA.» and the second segment there are ~0.15 s of silence (before, ~0.4 s)
    assert all(pause["segundos"] < 0.25 for pause in document["pausas"]), document["pausas"]
    assert document["muletillas"] and document["muletillas"][0]["entre"] == ["enseño", "IA."], document["muletillas"]
    assert again.returncode == 2 and "ya existe" in again.stderr, "no pisa un corte anterior sin --force"


def test_plan_mode_writes_nothing_and_a_wrong_text_exits_2():
    with tempfile.TemporaryDirectory() as folder:
        raw, project, _ = _synthetic_project(folder)
        plan = _run(PROGRAM, raw, "--salida", project, "--tramo", "Guido y", "IA.", "--plan")
        written = sorted(os.listdir(project))
        wrong = _run(PROGRAM, raw, "--salida", project, "--tramo", "chau", "IA.", "--json")
        protected = _run(PROGRAM, raw, "--salida", os.path.dirname(raw), "--transcripcion",
                         os.path.join(project, "PRUEBA.words.json"), "--tramo", "Guido y", "IA.")
    assert plan.returncode == 0 and "Plan: no se escribió nada" in plan.stdout and written == ["PRUEBA.words.json"]
    assert "Aire de los cortes: al ras" in plan.stdout and "s antes de la voz ·" in plan.stdout, plan.stdout
    assert wrong.returncode == 2 and json.loads(wrong.stdout)["error"]["code"] == "tramo"
    assert protected.returncode == 2 and "los crudos no se tocan" in protected.stderr


def test_the_air_options_are_applied_recorded_in_the_list_and_validated():
    with tempfile.TemporaryDirectory() as folder:
        raw, project, _ = _synthetic_project(folder)
        tight = json.loads(_run(PROGRAM, raw, "--salida", project, "--tramo", "Hola, soy [1]", "Guido.", "--plan",
                                "--json").stdout)
        loose = json.loads(_run(PROGRAM, raw, "--salida", project, "--tramo", "Hola, soy [1]", "Guido.", "--plan",
                                "--loose", "--json").stdout)
        custom = _run(PROGRAM, raw, "--salida", project, "--tramo", "Hola, soy [1]", "Guido.", "--loose", "--tail", "0,2",
                      "--continues", "--json")
        custom_document = json.loads(custom.stdout)
        with open(custom_document["salidas"]["cuts"], encoding="utf-8") as manifest_file:
            options = json.load(manifest_file)["opciones"]
        verified = check_cuts(custom_document["salidas"]["cuts"])
        too_tight = _run(PROGRAM, raw, "--salida", project, "--tramo", "Hola, soy [1]", "Guido.", "--lead", "0,01",
                         "--plan")
    tight_segment, loose_segment = tight["tramos"][0], loose["tramos"][0]
    assert tight["aire"]["modo"] == "al_ras" and loose["aire"]["modo"] == "suelto", (tight["aire"], loose["aire"])
    # A single segment, which is the end of the video: both keep the ending air; tight leaves less air before the voice
    assert tight_segment["aire_despues"] >= ENDING_TAIL_AFTER_WORD_SECONDS - 1e-3, tight_segment
    assert tight_segment["aire_antes"] < loose_segment["aire_antes"], (tight_segment, loose_segment)
    assert loose_segment["aire_despues"] >= LOOSE_TAIL_AFTER_WORD_SECONDS - 1e-3, loose_segment
    assert custom.returncode == 0 and verified.status == "ok", custom.stdout + verified.detail
    assert options["aire"] == {"modo": "a_medida", "antes_de_la_voz": LOOSE_LEAD_BEFORE_VOICE_SECONDS,
                               "despues_de_la_palabra": 0.2, "aire_del_final": False}, options
    assert 0.2 - 1e-3 <= custom_document["tramos"][0]["aire_despues"] <= 0.2 + FRAME + 1e-3, custom_document["tramos"]
    assert too_tight.returncode == 2 and "--lead" in too_tight.stderr, too_tight.stderr


def test_attach_cuts_leaves_the_list_next_to_a_reel_and_refuses_a_reel_of_another_length():
    with tempfile.TemporaryDirectory() as folder:
        raw, project, _ = _synthetic_project(folder)
        cut = _run(PROGRAM, raw, "--salida", project, "--tramo", "Hola, soy [2]", "IA.", "--json")
        video = json.loads(cut.stdout)["salidas"]["video"]
        versions = os.path.join(project, "versiones")
        os.makedirs(versions)
        reel = os.path.join(versions, "reel_v1.mp4")
        with open(video, "rb") as source, open(reel, "wb") as target:
            target.write(source.read())
        attached = _run(ATTACH_PROGRAM, reel, "--corte", video)
        verified = check_cuts(os.path.join(versions, "reel_v1.cuts.json"))
        other = os.path.join(versions, "reel_v2.mp4")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", video, "-t", "1", "-c", "copy", other], check=True)
        mismatch = _run(ATTACH_PROGRAM, other, "--corte", video)
        try:
            attach_to_reel(reel, raw)
            raise AssertionError("el crudo no tiene lista de cortes")
        except ManifestError:
            pass
    assert attached.returncode == 0 and verified.status == "ok", attached.stderr + verified.detail
    assert mismatch.returncode == 1 and "no es ese corte" in mismatch.stderr


def test_the_engine_reads_the_cuts_list_of_the_cut_and_its_copy_next_to_the_reel_passes_the_verifier():
    """M8: la lista de cortes es un contrato de tres (verification/reel_contracts.py). Con la que escribe cut.py, el motor
    sabe dónde cae el corte del video cortado (transcript.CutList) y la deja al lado del reel con las rutas reescritas
    (render), y el verificador encuentra esa copia y revisa con ella que ningún corte se coma una palabra."""
    render, transcript = _kinetic_engine()
    with tempfile.TemporaryDirectory() as folder:
        raw, project, _ = _synthetic_project(folder)
        result = _run(PROGRAM, raw, "--salida", project, "--tramo", "Hola, soy [2]", "IA.", "--tramo", "Hola, soy [1]",
                      "Guido.", "--json")
        outputs = json.loads(result.stdout)["salidas"]
        with open(outputs["cuts"], encoding="utf-8") as manifest_file:
            segments = json.load(manifest_file)["segmentos"]
        cuts = transcript.CutList.load_for(outputs["video"])
        script = transcript.Transcript.load(outputs["words"])
        second_hello = script.word("hola", after=script.word("ia"))
        versions = os.path.join(project, "versiones")
        os.makedirs(versions)
        reel = os.path.join(versions, "reel_v1.mp4")
        render._copy_cuts_manifest(outputs["video"], reel)
        copied_path = find_cuts_manifest(reel)
        with open(copied_path, encoding="utf-8") as copied_file:
            copied = json.load(copied_file)
        verified = check_cuts(copied_path)
        copied_source = os.path.normpath(os.path.join(versions, copied["fuente"]))
    assert result.returncode == 0, result.stderr
    assert len(segments) == 2, segments
    assert cuts.boundaries == [round(segments[0][1] - segments[0][0], 6)], (segments, cuts.boundaries)
    assert cuts.before(second_hello) == cuts.boundaries[0], "el corte cae justo antes del segundo «Hola»"
    assert os.path.basename(copied_path) == "reel_v1.cuts.json" and copied_source == os.path.normpath(raw), copied
    assert verified.status == "ok", verified.detail


def test_find_fillers_lists_voice_without_words_in_the_raw():
    with tempfile.TemporaryDirectory() as folder:
        raw, _, words_path = _synthetic_project(folder)
        result = _run(FILLERS_PROGRAM, raw, "--transcripcion", words_path, "--json")
    items = json.loads(result.stdout)["muletillas"]
    assert result.returncode == 0 and len(items) == 1 and items[0]["entre"] == ["enseño", "IA."], items


# ── Con los crudos reales ───────────────────────────────────────────────────────

def _real_exen_words(folder):
    """La transcripción precisa del crudo de EXEN6302 (se transcribe una vez por corrida)."""
    _require(RAW_EXEN6302)
    if "exen" not in _cache:
        transcribe = os.path.join(cutting_paths.TRANSCRIPTION_FOLDER, "transcribe.py")
        work = tempfile.mkdtemp(prefix="slate_cut_test_")
        result = subprocess.run([sys.executable, transcribe, RAW_EXEN6302, "--salida", work, "--json"],
                                capture_output=True, text=True, encoding="utf-8")
        if result.returncode != 0:
            raise AssertionError(f"Falló la transcripción del crudo de prueba. {(result.stderr or result.stdout)[-300:]}")
        _cache["exen"] = os.path.join(work, "EXEN6302.words.json")
    target = os.path.join(folder, "EXEN6302.words.json")
    with open(_cache["exen"], "rb") as source, open(target, "wb") as copy:
        copy.write(source.read())
    return target


def test_the_v7_tramos_of_exen6302_by_text_cut_no_word_and_keep_natural_pauses():
    with tempfile.TemporaryDirectory() as folder:
        _real_exen_words(folder)
        arguments = [RAW_EXEN6302, "--salida", folder, "--plan", "--json"]
        for start, end in V7_REQUESTS:
            arguments += ["--tramo", start, end]
        result = _run(PROGRAM, *arguments)
    document = json.loads(result.stdout)
    assert result.returncode == 0 and document["ok"], result.stdout
    assert len(document["tramos"]) == 8 and all(item["en_cuadro"] for item in document["tramos"])
    pauses = [item["segundos"] for item in document["pausas"]]
    # Tight (03/12/2026): ~0.05 s before the voice and ~0.10 s after the last word at each join
    assert all(0.12 <= pause <= 0.6 for pause in pauses), pauses
    assert document["tramos"][6]["texto"].endswith("profesión.") and document["tramos"][6]["aire_despues"] >= 0.1


def test_an_hdr_iphone_raw_comes_out_in_sdr_with_only_the_aac_track():
    _require(RAW_IMG_4554)
    with tempfile.TemporaryDirectory() as folder:
        words_path = os.path.join(folder, "IMG_4554.words.json")
        with open(words_path, "w", encoding="utf-8") as words_file:
            json.dump([{"word": "algo", "start": 20.0, "end": 20.4, "conf": 0.9}], words_file)
        result = _run(PROGRAM, RAW_IMG_4554, "--salida", folder, "--tiempos", "19,5", "21,5", "--json")
        document = json.loads(result.stdout)
        probe = subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries",
                                "stream=codec_type,codec_name,color_transfer,r_frame_rate", "-of", "json",
                                document["salidas"]["video"]], capture_output=True, text=True)
    streams = json.loads(probe.stdout)["streams"]
    assert result.returncode == 0 and document["hdr_a_sdr"], result.stdout
    assert [stream["codec_type"] for stream in streams] == ["video", "audio"] and streams[1]["codec_name"] == "aac"
    assert streams[0]["color_transfer"] == "bt709" and streams[0]["r_frame_rate"] == "60/1"


# ── Edges on the real voice (reel «skill», 03/12/2026) ─────────────────────────────
def _synthetic_voice(duration, events, seed=3):
    """16 kHz audio with a very quiet room and spans («voice»: a 150 Hz vowel with harmonics; «mouth»: a broadband
    mouth noise; «s»: an «s» between 3.5 and 7 kHz), events = [(start, end, kind, level)]."""
    from thresholds import ANALYSIS_SAMPLE_RATE
    generator = np.random.default_rng(seed)
    samples = generator.normal(0, 0.001, int(duration * ANALYSIS_SAMPLE_RATE))
    seconds = np.arange(len(samples)) / ANALYSIS_SAMPLE_RATE

    def band(count, low, high):
        spectrum = np.fft.rfft(generator.normal(0, 1, count))
        frequencies = np.fft.rfftfreq(count, 1 / ANALYSIS_SAMPLE_RATE)
        spectrum[(frequencies < low) | (frequencies > high)] = 0
        noise = np.fft.irfft(spectrum, count)
        return noise / np.sqrt(np.mean(noise ** 2))

    for start, end, kind, level in events:
        span = (seconds >= start) & (seconds < end)
        if kind == "voice":
            samples[span] += level * sum(np.sin(2 * np.pi * 150 * harmonic * seconds[span]) / harmonic
                                         for harmonic in (1, 2, 3, 4))
        elif kind == "mouth":
            samples[span] += level * band(int(span.sum()), 150, 6000)
        elif kind == "s":
            samples[span] += level * band(int(span.sum()), 3500, 7000)
    return samples.astype(np.float32)


def _real_voice_masks(analysis):
    from cut_points import placement_masks
    from transcriber import voice_masks_from_analysis
    return ignore_clicks(placement_masks(voice_masks_from_analysis(analysis)))


def test_cut_placement_requires_the_unfilled_sound_mask_from_transcription():
    from cut_points import placement_masks
    from transcriber import VoiceMasks, voice_masks_from_analysis

    samples = _synthetic_voice(3.0, [(0.50, 0.93, "mouth", 0.1 * 10 ** (-30 / 20)), (1.0, 1.5, "voice", 0.1)])
    masks = voice_masks_from_analysis(analyze(samples))
    assert masks.not_silent != masks.sound
    assert placement_masks(masks).not_silent == masks.sound
    try:
        VoiceMasks(masks.not_silent, masks.speech, masks.energy)
    except TypeError as error:
        assert "sound" in str(error), error
    else:
        raise AssertionError("El corte debe recibir la máscara de sonido sin rellenar los silencios entre ruidos.")


def test_a_mouth_noise_far_below_the_voice_does_not_move_the_start_earlier():
    # IMG_5022: a mouth noise 30 dB below the voice (1.57–1.87 s) counted as voice and the segment started 0.45 s before
    # the real voice. Now the edge goes tight to the voice and may land in the silence between the noise and the voice.
    analysis = analyze(_synthetic_voice(3.0, [(0.50, 0.90, "mouth", 0.1 * 10 ** (-30 / 20)), (1.0, 1.5, "voice", 0.1)]))
    masks = _real_voice_masks(analysis)
    words = _words([("Con", 0.93, 1.25), ("algo", 1.25, 1.5)])
    placed = place_segments(words, resolve_all(words, [TextRequest("Con", "algo")]), masks, FPS, 3.0,
                            CutAir(ending_air=False))
    assert 0.90 <= placed[0].start <= 0.97, placed
    check_with_verifier(analysis, words, placed)


def test_a_soft_s_at_both_borders_stays_inside_the_tramo():
    # A soft «s» at the start and at the end is glued to the vowel: it is part of the word and the cut does not eat it
    analysis = analyze(_synthetic_voice(3.0, [(0.92, 1.0, "s", 0.01), (1.0, 1.5, "voice", 0.1), (1.5, 1.64, "s", 0.01)]))
    masks = _real_voice_masks(analysis)
    words = _words([("Seis", 0.88, 1.64)])
    placed = place_segments(words, resolve_all(words, [TextRequest("Seis", "Seis")]), masks, FPS, 3.0,
                            CutAir(ending_air=False))
    assert placed[0].start <= 0.90 and placed[0].end >= 1.64, placed
    check_with_verifier(analysis, words, placed)


def run_all():
    tests = [(name, function) for name, function in sorted(globals().items()) if name.startswith("test_") and callable(function)]
    failures = skipped = 0
    for name, function in tests:
        try:
            function()
            print(f"  ✔ {name}")
        except Skipped as reason:
            skipped += 1
            print(f"  · {name} (omitida: {reason})")
        except Exception:
            failures += 1
            print(f"  ✘ {name}\n{traceback.format_exc()}")
    ran = len(tests) - skipped
    print(f"{ran - failures}/{ran} pruebas pasaron" + (f", {skipped} omitida(s)" if skipped else ""))
    return failures


if __name__ == "__main__":
    sys.exit(1 if run_all() else 0)
