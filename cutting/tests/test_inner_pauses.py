"""Tests of the pauses between words (cutting/inner_pauses.py, pause_signals.py, review_pauses.py and cut.py).

Run with the kit's Python (no pytest needed):  python cutting/tests/test_inner_pauses.py

They use synthetic audio and video built in a temporary folder: 150 Hz vowels as «words» and, in the video, a square
that moves during a pause (an «action», like preparing the mate). Nothing is written to «2 Crudos» or «3 Editados».
"""
import json
import os
import subprocess
import sys
import tempfile
import traceback

import numpy as np

CUTTING_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, CUTTING_FOLDER)

import cutting_paths  # noqa: E402,F401
from cli_common import use_utf8_output  # noqa: E402
from checks import find_cut_problems  # noqa: E402
from cut_points import CutAir, PlacedSegment, check_with_verifier, ignore_clicks, placement_masks  # noqa: E402
from cut_settings import (ACTION_MIN_MOTION_RATIO, EMPHASIS_MAX_SECONDS, EMPHASIS_MIN_ENERGY_JUMP_DB,  # noqa: E402
                          SENTENCE_MAX_SECONDS, UNINTENTIONAL_TARGET_SECONDS)
from cut_words import Word  # noqa: E402
from inner_pauses import (MarksError, Pause, PauseOptions, classify, decide, find_pauses, load_marks,  # noqa: E402
                          normalized, orphan_marks, resolve_marks, shorten_pauses, write_mark)
from pause_signals import Prosody, measure_motion  # noqa: E402
from reel_contracts import (PAUSE_CONFIDENCE_HIGH, PAUSE_CONFIDENCE_LOW, PAUSE_DECIDED_BY_CLASSIFIER,  # noqa: E402
                            PAUSE_DECIDED_BY_CLAUDE_MARK, PAUSE_DECIDED_BY_KEEP_PAUSE, PAUSE_DECIDED_BY_KEEP_PAUSES,
                            PAUSE_DECIDED_BY_PERSON_MARK, PAUSE_KIND_ACTION, PAUSE_KIND_EMPHASIS, PAUSE_KIND_MICRO,
                            PAUSE_KIND_SENTENCE, PAUSE_KIND_UNINTENTIONAL, PAUSE_KIND_WITH_VOICE, PAUSES_SCHEMA,
                            pause_id)
from thresholds import ANALYSIS_SAMPLE_RATE, FFMPEG  # noqa: E402
from transcriber import voice_masks_from_analysis  # noqa: E402
from voice_analysis import analyze  # noqa: E402

use_utf8_output()

CUT_PROGRAM = os.path.join(CUTTING_FOLDER, "cut.py")
REVIEW_PROGRAM = os.path.join(CUTTING_FOLDER, "review_pauses.py")
FPS = 30
AUDIO_RATE = 48000
# «Hola | que tal. | Bien gracias.»: a 0.40 s hesitation between «Hola» and «que», and 1.0 s between «tal.» and «Bien»
# with a square moving in the video (an action, like preparing the mate)
VOICES = [("Hola", 0.50, 0.90), ("que", 1.30, 1.60), ("tal.", 1.60, 1.90), ("Bien", 2.90, 3.30), ("gracias.", 3.30, 3.70)]
DURATION = 4.5
ACTION_SPAN = (2.0, 2.8)
LEAD = 0.05   # the precise transcription starts each word 0.05 s before its voice


def _run(program, *arguments):
    env = dict(os.environ, CUT_AGENT="1")
    env.pop("PYTHONIOENCODING", None)
    return subprocess.run([sys.executable, program, *arguments], capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, env=env)


def _voice_audio(rate, voices=VOICES, duration=DURATION, louder=None):
    """150 Hz vowels with harmonics in each span of voices; louder = (text, dB) raises that word."""
    seconds = np.arange(int(duration * rate)) / rate
    audio = np.random.default_rng(5).normal(0, 0.001, len(seconds))
    for text, start, end in voices:
        gain = 10 ** ((louder[1] if louder and louder[0] == text else 0.0) / 20)
        inside = (seconds >= start) & (seconds < end)
        audio[inside] += 0.1 * gain * sum(np.sin(2 * np.pi * 150 * harmonic * seconds[inside]) / harmonic
                                          for harmonic in (1, 2, 3, 4))
    return audio.astype(np.float32)


def _words(voices=VOICES):
    return [Word(text, start - LEAD, end, 0.95) for text, start, end in voices]


def _masks(analysis):
    return ignore_clicks(placement_masks(voice_masks_from_analysis(analysis)))


def _synthetic_raw(folder, name="PAUSA.mp4"):
    """A raw file: a still gray video with a square moving during ACTION_SPAN, and the voice of VOICES."""
    raw = os.path.join(folder, name)
    audio_path = os.path.join(folder, "voz.raw")
    _voice_audio(AUDIO_RATE).tofile(audio_path)
    moving_box = (f"[0:v][1:v]overlay=x='100+(t-{ACTION_SPAN[0]})*900':y=700:"
                  f"enable='between(t,{ACTION_SPAN[0]},{ACTION_SPAN[1]})'[video]")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s=1080x1920:r={FPS}:d={DURATION}",
                    "-f", "lavfi", "-i", f"color=c=white:s=300x300:r={FPS}:d={DURATION}",
                    "-f", "f32le", "-ar", str(AUDIO_RATE), "-ac", "1", "-i", audio_path,
                    "-filter_complex", moving_box, "-map", "[video]", "-map", "2:a", "-t", str(DURATION),
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", raw], check=True)
    with open(os.path.join(folder, "PAUSA.words.json"), "w", encoding="utf-8") as words_file:
        json.dump([{"word": word.text, "start": round(word.start, 2), "end": word.end, "conf": 0.95}
                   for word in _words()], words_file, ensure_ascii=False)
    return raw


def _pause(before, after, start, end):
    return Pause(pause_id("X.MOV", 0, before, after), 1, 0, before, after, start, end)


# ── Kinds (measured, without AI) ──────────────────────────────────────────────────
def test_each_kind_of_pause_comes_from_its_signals():
    flat = Prosody(energy_jump_db=-8.0, pitch_jump_semitones=-1.0)
    assert classify(_pause("pasos", "y", 1.0, 1.23), flat, 1.1, False, False).kind == PAUSE_KIND_UNINTENTIONAL
    assert classify(_pause("semanas.", "Se", 1.0, 2.06), flat, 2.9, False, False).kind == PAUSE_KIND_ACTION
    assert classify(_pause("semanas.", "Se", 1.0, 1.30), flat, 1.0, False, False).kind == PAUSE_KIND_SENTENCE
    stressed = Prosody(energy_jump_db=8.9, pitch_jump_semitones=1.6)
    emphasis = classify(_pause("explicás", "una", 1.0, 1.30), stressed, 1.0, False, False)
    assert emphasis.kind == PAUSE_KIND_EMPHASIS and "dB más fuerte" in emphasis.reasons[0], emphasis
    keyword = classify(_pause("llama", "skill.", 1.0, 1.30), flat, 1.0, False, True)
    assert keyword.kind == PAUSE_KIND_EMPHASIS and keyword.signals["emphasis_word"], keyword
    assert classify(_pause("a", "la", 1.0, 1.08), flat, 1.0, False, False).kind == PAUSE_KIND_MICRO
    assert classify(_pause("enseño", "IA.", 1.0, 1.4), flat, 1.0, True, False).kind == PAUSE_KIND_WITH_VOICE
    # Strong motion in a short pause (moving the head) is not an action
    assert classify(_pause("horas", "a", 1.0, 1.22), flat, 3.1, False, False).kind == PAUSE_KIND_UNINTENTIONAL


def test_a_signal_close_to_its_threshold_lowers_the_confidence():
    clear = classify(_pause("pasos", "y", 1.0, 1.25), Prosody(-10.0, -1.0), 1.0, False, False)
    near_emphasis = classify(_pause("pasos", "y", 1.0, 1.25), Prosody(EMPHASIS_MIN_ENERGY_JUMP_DB - 0.5, 0.5), 1.0,
                             False, False)
    near_action = classify(_pause("tal.", "Bien", 1.0, 2.0), Prosody(-3.0, 0.0), ACTION_MIN_MOTION_RATIO + 0.1, False,
                           False)
    assert clear.confidence == PAUSE_CONFIDENCE_HIGH and not clear.confidence_reasons, clear
    assert near_emphasis.confidence == PAUSE_CONFIDENCE_LOW and "énfasis" in near_emphasis.confidence_reasons[0]
    assert near_action.kind == PAUSE_KIND_ACTION and near_action.confidence == PAUSE_CONFIDENCE_LOW, near_action


def test_each_kind_has_its_target_and_short_gains_are_not_worth_a_cut():
    options = PauseOptions()
    doubt = decide(classify(_pause("pasos", "y", 1.0, 1.4), Prosody(-8.0, 0.0), 1.0, False, False), options)
    sentence = decide(classify(_pause("mismo.", "Cada", 1.0, 1.86), Prosody(-3.0, 0.0), 1.2, False, False), options)
    emphasis = decide(classify(_pause("explicás", "una", 1.0, 1.6), Prosody(9.0, 1.0), 1.0, False, False), options)
    action = decide(classify(_pause("semanas.", "Se", 1.0, 2.06), Prosody(-3.0, 0.0), 2.9, False, False), options)
    small = decide(classify(_pause("pasos", "y", 1.0, 1.17), Prosody(-8.0, 0.0), 1.0, False, False), options)
    assert doubt.target == UNINTENTIONAL_TARGET_SECONDS and sentence.target == SENTENCE_MAX_SECONDS
    assert emphasis.target == EMPHASIS_MAX_SECONDS and action.target is None
    assert small.target is None, "achicar 0,05 s no se nota y suma un corte"


# ── Who decides: --keep-pauses > person > Claude > --keep-pause > measurement ─────────
def test_the_person_beats_claude_who_beats_keep_pause_who_beats_the_measurement():
    doubt = classify(_pause("pasos", "y", 1.0, 1.4), Prosody(-8.0, 0.0), 1.0, False, False)
    person = {"id": doubt.id, "decision": "keep", "author": "guido", "at": "2026-12-03T10:00:00-03:00"}
    claude = {"id": doubt.id, "decision": "shorten", "author": "claude", "at": "2026-12-03T09:00:00-03:00",
              "needs_review": True}
    pair = ((normalized("pasos"), normalized("y")),)
    assert decide(doubt, PauseOptions()).decided_by == PAUSE_DECIDED_BY_CLASSIFIER
    kept = decide(doubt, PauseOptions(keep_pairs=pair))
    assert kept.decided_by == PAUSE_DECIDED_BY_KEEP_PAUSE and kept.target is None
    by_claude = decide(doubt, PauseOptions(keep_pairs=pair, marks=resolve_marks([claude])))
    assert by_claude.decided_by == PAUSE_DECIDED_BY_CLAUDE_MARK and by_claude.target == UNINTENTIONAL_TARGET_SECONDS
    assert by_claude.mark["needs_review"], "la marca dudosa de Claude se aplica igual hasta que decida la persona"
    by_person = decide(doubt, PauseOptions(marks=resolve_marks([claude, person])))
    assert by_person.decided_by == PAUSE_DECIDED_BY_PERSON_MARK and by_person.target is None
    everything = decide(doubt, PauseOptions(keep_all=True, marks=resolve_marks([claude])))
    assert everything.decided_by == PAUSE_DECIDED_BY_KEEP_PAUSES and everything.target is None
    ok = decide(doubt, PauseOptions(marks=resolve_marks([dict(claude, decision="ok")])))
    assert ok.target == UNINTENTIONAL_TARGET_SECONDS, "«ok» corta como dice la clase"


def test_claude_never_overwrites_a_mark_of_the_person_and_orphans_are_found():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "X.pause_marks.json")
        write_mark(path, "X.MOV", "pabc", "shorten", "claude", "2026-12-03T09:00:00-03:00", needs_review=True)
        write_mark(path, "X.MOV", "pabc", "keep", "claude", "2026-12-03T09:05:00-03:00")
        write_mark(path, "X.MOV", "pabc", "ok", "guido", "2026-12-03T10:00:00-03:00")
        try:
            write_mark(path, "X.MOV", "pabc", "shorten", "claude", "2026-12-03T11:00:00-03:00")
            raise AssertionError("Claude pisó la marca de la persona")
        except MarksError as error:
            assert "persona" in str(error)
        marks = load_marks(path)
        with open(path, encoding="utf-8") as marks_file:
            document = json.load(marks_file)
    assert document["schema"] == "slate.pause_marks/1" and len(marks) == 2, marks
    person, claude = resolve_marks(marks)["pabc"]
    assert person["author"] == "guido" and claude["decision"] == "keep" and not claude["needs_review"], marks
    found = _pause("pasos", "y", 1.0, 1.4)
    assert [mark["id"] for mark in orphan_marks(marks + [dict(marks[0], id=found.id)], [found])] == ["pabc", "pabc"]


def test_the_first_mark_creates_a_marks_folder_that_does_not_exist_yet():
    # review_pauses.py --salida <new folder>: the first mark used to fail with FileNotFoundError
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "proyecto nuevo", "skill", "X.pause_marks.json")
        mark = write_mark(path, "../X.MOV", "pabc", "keep", "claude", "2026-12-03T09:00:00-03:00")
        marks = load_marks(path)
    assert mark["id"] == "pabc" and [saved["id"] for saved in marks] == ["pabc"], marks


def test_an_orphan_mark_is_reported_even_when_the_segments_have_no_pauses():
    # «que tal.» has no pause between its words: the plan used to return before writing the pause warnings
    with tempfile.TemporaryDirectory() as folder:
        raw = _synthetic_raw(folder)
        project = os.path.join(folder, "proyecto")
        write_mark(os.path.join(project, "PAUSA.pause_marks.json"), "../PAUSA.mp4", "p0000000000", "keep", "guido",
                   "2026-12-03T10:00:00-03:00")
        result = _run(CUT_PROGRAM, raw, "--transcripcion", os.path.join(folder, "PAUSA.words.json"), "--salida",
                      project, "--tramo", "que", "tal.", "--plan")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "Pausas entre palabras" not in output, output
    assert "p0000000000" in output and "no encuentra su pausa" in output, output


# ── Shortening: the segment is split with the edges of any cut ──────────────────
def test_a_doubt_inside_a_tramo_is_shortened_without_eating_any_word():
    samples = _voice_audio(ANALYSIS_SAMPLE_RATE)
    analysis = analyze(samples)
    masks = _masks(analysis)
    words = _words()
    segment = PlacedSegment(0.42, 3.80, None, 0, len(words) - 1, 0.05, 0.10)
    pauses = find_pauses(words, [segment], masks, "PAUSA.mp4", analysis, samples)
    doubt = next(pause for pause in pauses if pause.before_text == "Hola")
    placed = shorten_pauses([segment], words, masks, FPS, DURATION, pauses)
    assert doubt.kind == PAUSE_KIND_UNINTENTIONAL and doubt.shortened, doubt
    assert abs(doubt.result_duration - UNINTENTIONAL_TARGET_SECONDS) <= 2 / FPS, doubt
    assert len(placed) == 3, "se parten la duda y la pausa entre oraciones (sin el video no se ve la acción)"
    assert not find_cut_problems(analysis, words, [[part.start, part.end] for part in placed])
    check_with_verifier(analysis, words, placed)


def test_the_emphasis_word_option_turns_a_pause_into_emphasis():
    samples = _voice_audio(ANALYSIS_SAMPLE_RATE)
    analysis = analyze(samples)
    words = _words()
    segment = PlacedSegment(0.42, 3.80, None, 0, len(words) - 1, 0.05, 0.10)
    pauses = find_pauses(words, [segment], _masks(analysis), "PAUSA.mp4", analysis, samples,
                         options=PauseOptions(emphasis_words=(normalized("que"),)))
    assert next(pause for pause in pauses if pause.after_text == "que").kind == PAUSE_KIND_EMPHASIS


def test_a_louder_word_after_the_pause_is_measured_as_emphasis():
    samples = _voice_audio(ANALYSIS_SAMPLE_RATE, louder=("que", 9.0))
    analysis = analyze(samples)
    words = _words()
    pauses = find_pauses(words, [PlacedSegment(0.42, 3.80, None, 0, len(words) - 1, 0.05, 0.10)], _masks(analysis),
                         "PAUSA.mp4", analysis, samples)
    stressed = next(pause for pause in pauses if pause.after_text == "que")
    assert stressed.kind == PAUSE_KIND_EMPHASIS and stressed.signals["energy_jump_db"] > 5, stressed


# ── Motion: always on the voice's raw file ────────────────────────────────────
def test_motion_is_measured_on_the_raw_and_a_moving_pause_is_an_action():
    with tempfile.TemporaryDirectory() as folder:
        raw = _synthetic_raw(folder)
        motion = measure_motion(raw)
        result = _run(CUT_PROGRAM, raw, "--transcripcion", os.path.join(folder, "PAUSA.words.json"), "--salida",
                      os.path.join(folder, "proyecto"), "--tramo", "Hola", "gracias.", "--plan", "--json")
    document = json.loads(result.stdout)
    assert result.returncode == 0, result.stdout + result.stderr
    assert motion.peak_between(*ACTION_SPAN) > 5 * max(motion.peak_between(0.5, 0.9), 0.1)
    assert document["movimiento_medido_en"] == raw, "el movimiento se mide en el crudo de la voz, no en otro video"
    kinds = {(pause["before"]["word"], pause["after"]["word"]): pause for pause in document["pausas_entre_palabras"]}
    assert kinds[("Hola", "que")]["kind"] == PAUSE_KIND_UNINTENTIONAL and kinds[("Hola", "que")]["shortened"]
    action = kinds[("tal.", "Bien")]
    assert action["kind"] == PAUSE_KIND_ACTION and not action["shortened"], action
    assert action["signals"]["motion_ratio"] >= ACTION_MIN_MOTION_RATIO, action


def test_the_cut_writes_its_pauses_and_a_mark_changes_what_is_cut():
    with tempfile.TemporaryDirectory() as folder:
        raw = _synthetic_raw(folder)
        project = os.path.join(folder, "proyecto")
        words_path = os.path.join(folder, "PAUSA.words.json")
        first = _run(CUT_PROGRAM, raw, "--transcripcion", words_path, "--salida", project, "--tramo", "Hola",
                     "gracias.", "--json")
        document = json.loads(first.stdout)
        with open(document["salidas"]["pauses"], encoding="utf-8") as pauses_file:
            pauses = json.load(pauses_file)
        doubt = next(pause for pause in pauses["pauses"] if pause["before"]["word"] == "Hola")
        review = _run(REVIEW_PROGRAM, raw, "--transcripcion", words_path, "--salida", project, "--json")
        listed = json.loads(review.stdout)
        marked = _run(REVIEW_PROGRAM, raw, "--transcripcion", words_path, "--salida", project, "--mark",
                      doubt["id"][:6], "keep", "--author", "guido")
        refused = _run(REVIEW_PROGRAM, raw, "--transcripcion", words_path, "--salida", project, "--mark",
                       doubt["id"], "shorten", "--author", "claude", "--needs-review")
        marks_path = os.path.join(project, "PAUSA.pause_marks.json")
        marks = load_marks(marks_path)
        write_mark(marks_path, "../PAUSA.mp4", "p0000000000", "keep", "claude", "2026-12-03T10:00:00-03:00")
        second = _run(CUT_PROGRAM, raw, "--transcripcion", words_path, "--salida", project, "--tramo", "Hola",
                      "gracias.", "--json", "--plan")
        again = json.loads(second.stdout)
    assert first.returncode == 0 and pauses["schema"] == PAUSES_SCHEMA and pauses["motion_source"] == "../PAUSA.mp4"
    assert doubt["shortened"] and doubt["confidence"] in ("high", "low") and doubt["mark"] is None, doubt
    assert review.returncode == 0 and any(item["id"] == doubt["id"] and "‖" in item["contexto"]
                                          for item in listed["pausas"]), listed
    assert marked.returncode == 0 and refused.returncode == 1 and "persona" in refused.stderr, refused.stderr
    assert [mark["author"] for mark in marks] == ["guido"], marks
    kept = next(pause for pause in again["pausas_entre_palabras"] if pause["id"] == doubt["id"])
    assert kept["decided_by"] == PAUSE_DECIDED_BY_PERSON_MARK and not kept["shortened"], kept
    assert len(again["tramos"]) == len(document["tramos"]) - 1, "la marca de la persona deja la pausa entera"
    assert any("p0000000000" in warning for warning in again["avisos_de_pausas"]), "una marca huérfana avisa"


def test_keep_pause_and_keep_pauses_leave_the_pauses_as_they_are():
    with tempfile.TemporaryDirectory() as folder:
        raw = _synthetic_raw(folder)
        words_path = os.path.join(folder, "PAUSA.words.json")
        common = [raw, "--transcripcion", words_path, "--salida", os.path.join(folder, "p"), "--tramo", "Hola",
                  "gracias.", "--plan", "--json"]
        one = json.loads(_run(CUT_PROGRAM, *common, "--keep-pause", "hola", "Que").stdout)
        none = json.loads(_run(CUT_PROGRAM, *common, "--keep-pauses").stdout)
        missing = json.loads(_run(CUT_PROGRAM, *common, "--keep-pause", "chau", "nada").stdout)
    doubt = next(pause for pause in one["pausas_entre_palabras"] if pause["before"]["word"] == "Hola")
    assert doubt["decided_by"] == PAUSE_DECIDED_BY_KEEP_PAUSE and not doubt["shortened"], doubt
    assert all(not pause["shortened"] for pause in none["pausas_entre_palabras"]) and len(none["tramos"]) == 1
    assert any("chau" in warning for warning in missing["avisos_de_pausas"]), missing["avisos_de_pausas"]


def run_all():
    tests = [(name, function) for name, function in sorted(globals().items()) if name.startswith("test_") and callable(function)]
    failures = 0
    for name, function in tests:
        try:
            function()
            print(f"  ✔ {name}")
        except Exception:
            failures += 1
            print(f"  ✘ {name}\n{traceback.format_exc()}")
    print(f"{len(tests) - failures}/{len(tests)} pruebas pasaron")
    return failures


if __name__ == "__main__":
    sys.exit(1 if run_all() else 0)
