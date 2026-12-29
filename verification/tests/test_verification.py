"""Pruebas del verificador de reels y del hook que bloquea subidas sin verificar.

Correr con el Python del kit (no necesita pytest):  python verification/tests/test_verification.py
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import traceback
from dataclasses import replace

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from voice_analysis import VoiceAnalysis, analyze, mean_db, room_margin_db  # noqa: E402
from PIL import Image  # noqa: E402

from checks import (ERROR, INFO, OK, WARNING, Word, check_format, check_loudness, check_room_tone,  # noqa: E402
                    find_cut_problems, find_ending_problems, sibilant_probe_window, verify_reel)
from contact_sheet import choose_frames, make_contact_sheet  # noqa: E402
from layout_checks import check_layout, load_layout  # noqa: E402
from instagram_zones import (BOTTOM_CAPTION_TOP_PX, CAUTION_ACCENT_MIN_HEIGHT_PX, CAUTION_WHITE_MIN_HEIGHT_PX,  # noqa: E402
                             EDGE_ZONE_NAME, FRAME_SIZE, RIGHT_BUTTONS_LEFT_PX, RIGHT_BUTTONS_TOP_PX, SIDE_MARGIN_PX,
                             TOP_BAR_HEIGHT_PX, TOP_CAUTION_BOTTOM_PX, ZONES, cautions, intrusions, safe_area)
from closing_question import (FORMATS, INTENTIONS, REQUEST_TYPES, closing_of_script,
                              review_closing)  # noqa: E402
from pre_upload_hook import EXIT_ALLOW, EXIT_BLOCK, find_uploads, run  # noqa: E402
from script_hook import find_saves  # noqa: E402
from reel_contracts import (CUTS_MANIFEST_SUFFIX, LAYOUT_SCHEMA, MANIFEST_UNVERIFIABLE_KEY,  # noqa: E402
                            TARGET_LOUDNESS_LUFS, WORDS_SUFFIX)
from terminal_report import Reporter  # noqa: E402
from thresholds import ANALYSIS_SAMPLE_RATE, CONTACT_SHEET_SUFFIX, CUT_SIBILANT_PROBE_SECONDS, FFMPEG, REVIEW_FOLDER  # noqa: E402

# Sin esto, con la salida redirigida (cp1252 en Windows) el ✔ del resumen rompe la suite aunque las pruebas pasen.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

ROOM_TONE_AMPLITUDE = 0.002
HOOK_SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "pre_upload_hook.py"))
SCRIPT_HOOK = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "script_hook.py"))
KIT_PYTHON = "~/ekia/python/Scripts/python.exe"
KIT_TOOLS = "~/ekia/tools"
POWERSHELL_PYTHON = '"$HOME\\ekia\\python\\Scripts\\python.exe"'
POWERSHELL_TOOLS = "$HOME\\ekia\\tools"
CUT_REEL_SPANS = [(0.2, 0.8), (1.3, 2.0)]      # la voz suena hasta el último cuadro: la última palabra queda cortada
GOOD_REEL_SPANS = [(0.2, 0.8), (1.0, 1.4)]
GOOD_REEL_WORDS = [("hola", 0.2, 0.8), ("chau", 1.0, 1.4)]
CLAUDE_CODE_BLOCKING_EXIT = 2                   # el único código de salida con el que Claude Code bloquea un comando


def _band_noise(rng, count, low_hz, high_hz):
    """Ruido que suena solo entre low_hz y high_hz, con valor eficaz 1."""
    spectrum = np.fft.rfft(rng.normal(0, 1, count))
    frequencies = np.fft.rfftfreq(count, 1 / ANALYSIS_SAMPLE_RATE)
    spectrum[(frequencies < low_hz) | (frequencies > high_hz)] = 0
    noise = np.fft.irfft(spectrum, count)
    return (noise / np.sqrt(np.mean(noise ** 2))).astype(np.float32)


def _audio(duration, events, hum=0.0):
    """Audio sintético: ruido de habitación y tramos de «voice» (vocal con armónicos), «rumble» (golpe grave de
    60 Hz), «hiss» (ruido agudo que también toca la banda de la voz), «s» (ruido solo entre 3 y 7,5 kHz: una «s» o
    una respiración, según su nivel), «inhale» (ruido entre 1 y 3 kHz: el timbre de una inhalación, con la energía
    abajo de la banda de las «s») o «tone200» (un tono de 200 Hz, en la banda de la voz).
    events = [(inicio, fin, tipo)] o [(inicio, fin, tipo, ganancia)]. hum: zumbido de 50 y 100 Hz de fondo (una
    habitación ruidosa en los graves, como la de EXEN6302)."""
    rng = np.random.default_rng(7)
    samples = rng.normal(0, ROOM_TONE_AMPLITUDE, int(duration * ANALYSIS_SAMPLE_RATE)).astype(np.float32)
    seconds = np.arange(len(samples)) / ANALYSIS_SAMPLE_RATE
    if hum:
        samples += (hum * np.sin(2 * np.pi * 50 * seconds) + 0.7 * hum * np.sin(2 * np.pi * 100 * seconds + 1)).astype(np.float32)
    for start, end, kind, *rest in events:
        gain = rest[0] if rest else 1.0
        span = (seconds >= start) & (seconds < end)
        if kind == "voice":
            samples[span] += gain * sum(amplitude * np.sin(2 * np.pi * frequency * seconds[span])
                                        for frequency, amplitude in ((220, 0.08), (440, 0.05), (660, 0.03)))
        elif kind == "rumble":
            samples[span] += gain * 0.08 * np.sin(2 * np.pi * 60 * seconds[span])
        elif kind == "hiss":
            samples[span] += gain * np.diff(rng.normal(0, 0.05, span.sum() + 1)).astype(np.float32)
        elif kind == "s":
            samples[span] += gain * _band_noise(rng, int(span.sum()), 3000, 7500)
        elif kind == "inhale":
            samples[span] += gain * _band_noise(rng, int(span.sum()), 1000, 3000)
        elif kind == "tone200":
            samples[span] += gain * np.sin(2 * np.pi * 200 * seconds[span])
    return analyze(samples)


def _excess(analysis, start, end):
    """(banda de la voz, banda de las «s», volumen total), en dB sobre la habitación, entre esos dos tiempos."""
    return (mean_db(analysis.voice_band, start, end) - analysis.room_voice_db,
            mean_db(analysis.sibilant_band, start, end) - analysis.room_sibilant_db,
            mean_db(analysis.energy, start, end) - analysis.floor_db)


def test_a_voice_at_raw_zero_is_preserved_but_positive_cuts_are_still_checked():
    analysis = _audio(2.0, [(0, 0.6, "voice"), (1.0, 1.6, "voice")])
    words = [Word("No", 0.0, 0.6), Word("gracias", 1.0, 1.6)]
    assert not find_cut_problems(analysis, words, [[0.0, 2.0]]), (
        "ERROR: se atribuyó al montaje la voz al inicio del original. POR QUÉ: se conservan todas las muestras. "
        "CÓMO: distinguí el borde cero de un recorte en verification/checks.py.")
    for segments in ([[0.01, 2.0]], [[0.0, 0.35]], [[0.0, 0.84], [1.12, 2.0]]):
        assert find_cut_problems(analysis, words, segments), (
            f"ERROR: se aceptó un corte en la voz ({segments}). POR QUÉ: se pierde parte de una palabra. "
            "CÓMO: mantené el control de los bordes interiores en verification/checks.py.")

def test_flags_a_cut_right_after_a_word_whose_ending_still_sounds():
    # La transcripción dice que la palabra termina en 1.50, pero la voz sigue hasta 1.62.
    analysis = _audio(4.0, [(1.0, 1.62, "voice")])
    problems = find_cut_problems(analysis, [Word("trabajo", 1.0, 1.5)], [[0.5, 1.58]])
    assert len(problems) == 1 and "trabajo" in problems[0]


def test_flags_a_cut_that_eats_the_s_like_profesion_in_v2():
    analysis = _audio(4.0, [(1.0, 1.4, "voice"), (1.4, 1.6, "hiss")])
    problems = find_cut_problems(analysis, [Word("profesión", 1.0, 1.38)], [[0.5, 1.5]])
    assert len(problems) == 1 and "profesión" in problems[0]


def test_accepts_a_cut_with_enough_air_after_the_word():
    analysis = _audio(4.0, [(1.0, 1.62, "voice")])
    assert find_cut_problems(analysis, [Word("trabajo", 1.0, 1.5)], [[0.5, 1.88]]) == []


def test_accepts_a_tight_cut_when_the_voice_already_stopped():
    analysis = _audio(4.0, [(1.0, 1.5, "voice")])
    assert find_cut_problems(analysis, [Word("trabajo", 1.0, 1.5)], [[0.5, 1.56]]) == []


def test_ignores_a_low_thump_at_the_cut_like_after_trabajar():
    analysis = _audio(4.0, [(1.0, 1.5, "voice"), (1.6, 1.9, "rumble")])
    assert find_cut_problems(analysis, [Word("trabajar", 1.0, 1.5)], [[0.5, 1.77]]) == []


def test_flags_a_cut_in_the_middle_of_a_word():
    analysis = _audio(4.0, [(1.0, 1.8, "voice")])
    problems = find_cut_problems(analysis, [Word("inteligencia", 1.0, 1.8)], [[0.5, 1.4]])
    assert len(problems) == 1 and "mitad" in problems[0]


def test_flags_a_segment_that_starts_inside_a_word_and_accepts_one_with_lead():
    analysis = _audio(4.0, [(2.0, 2.6, "voice")])
    words = [Word("hola", 2.0, 2.6)]
    assert any("arranca" in problem for problem in find_cut_problems(analysis, words, [[2.3, 3.5]]))
    assert find_cut_problems(analysis, words, [[1.9, 3.5]]) == []


QUIET_WORD_GAIN = 0.15      # una palabra 15 dB sobre la habitación: así una respiración no queda «apagada» al lado
BREATH_GAIN = 0.01          # agudos +16 dB sobre la habitación, como las respiraciones de EXEN6302 (+12 a +17)


def test_a_breath_after_the_word_is_not_taken_for_its_ending():
    # Q1: después de «trabajo.» hay un silencio y una inhalación; el corte cae adentro de la inhalación.
    word = [Word("trabajo", 1.0, 1.5)]
    breath = _audio(4.0, [(1.0, 1.5, "voice", QUIET_WORD_GAIN), (1.68, 1.93, "s", BREATH_GAIN)])
    assert 12 < _excess(breath, 1.72, 1.76)[1] < 22, "la inhalación suena en los agudos como una «s» suave"
    assert find_cut_problems(breath, word, [[0.5, 1.76]]) == []
    # La «s» final arranca hasta 0,07 s después de la vocal («técnicos.»): con 0,08 s de silencio todavía es la palabra.
    final_s = _audio(4.0, [(1.0, 1.5, "voice", QUIET_WORD_GAIN), (1.58, 1.83, "s", BREATH_GAIN)])
    problems = find_cut_problems(final_s, word, [[0.5, 1.66]])
    assert len(problems) == 1 and "trabajo" in problems[0], problems


def test_a_breath_before_the_word_is_not_taken_for_its_beginning():
    # Q1: la transcripción pone el principio de «Vamos» en la inhalación que viene antes de la voz.
    word = [Word("Vamos", 1.0, 1.8)]
    breath = _audio(4.0, [(1.0, 1.25, "s", BREATH_GAIN), (1.35, 1.8, "voice", QUIET_WORD_GAIN)])
    assert find_cut_problems(breath, word, [[1.01, 3.5]]) == []
    # Una «s» inicial está pegada a la vocal: cortar ahí sí se come el principio.
    initial_s = _audio(4.0, [(1.0, 1.25, "s", BREATH_GAIN), (1.28, 1.8, "voice", QUIET_WORD_GAIN)])
    problems = find_cut_problems(initial_s, word, [[1.01, 3.5]])
    assert len(problems) == 1 and "Vamos" in problems[0], problems


INHALE_GAIN = 0.03          # una inhalación con su timbre: +18 dB sobre la habitación en la banda de las «s»


def test_an_inhale_glued_to_the_next_word_is_told_apart_from_an_s_by_its_timbre():
    # X4: en IMG_4554, una entrada 0,02 s antes de «En» (148,70 s) cae en una inhalación pegada a la voz y se marcaba.
    word = [Word("En", 1.25, 1.8)]
    inhale = _audio(4.0, [(1.0, 1.30, "inhale", INHALE_GAIN), (1.30, 1.8, "voice", QUIET_WORD_GAIN)])
    voice, sibilant, _ = _excess(inhale, 1.23, 1.27)
    assert voice < 9 < 12 < sibilant, ("la inhalación suena en los agudos como una «s» y no deja silencio antes de la "
                                       f"voz: {voice:.1f}, {sibilant:.1f}")
    assert find_cut_problems(inhale, word, [[1.23, 3.5]]) == []
    # Con el timbre de una «s», pegada a la vocal: cortar ahí se come el principio de la palabra.
    initial_s = _audio(4.0, [(1.0, 1.30, "s", BREATH_GAIN), (1.30, 1.8, "voice", QUIET_WORD_GAIN)])
    problems = find_cut_problems(initial_s, word, [[1.23, 3.5]])
    assert len(problems) == 1 and "En" in problems[0], problems
    # Con el timbre de una inhalación pero corta, como una «j» o una «h» aspirada: es parte de la palabra.
    word = [Word("Justo", 1.24, 1.8)]
    jota = _audio(4.0, [(1.24, 1.30, "inhale", INHALE_GAIN), (1.30, 1.8, "voice", QUIET_WORD_GAIN)])
    problems = find_cut_problems(jota, word, [[1.24, 3.5]])
    assert len(problems) == 1 and "Justo" in problems[0], problems


def test_an_inhale_that_runs_into_an_s_does_not_excuse_a_cut_inside_the_s():
    # Hallazgo de Codex en el PR 15: sin silencio entre la inhalación y la «s», las dos quedan en un mismo tramo de
    # agudos y el promedio suena a inhalación; un corte adentro de la «s» igual se la come.
    # Por ventana de 10 ms, con los niveles de su ejemplo (agudos / banda de 1–2,5 kHz): inhalación 30/36 dB durante
    # 0,3 s, «s» 32/14 dB durante 0,06 s y la vocal. Se arma el análisis a mano: con ruido sintético, los bordes
    # abruptos entre la inhalación y la «s» suenan como un golpe en la banda de la voz y parten el tramo en dos.
    silence, inhale, s, vowel = 100, 30, 6, 44
    def series(*levels):
        return np.array([level for count, level in zip((silence, inhale, s, vowel, silence), levels)
                         for _ in range(count)], dtype=np.float32)
    analysis = VoiceAnalysis(energy=series(0, 20, 22, 30, 0), voice_band=series(0, 4, 3, 25, 0),
                             sibilant_band=series(0, 30, 32, 10, 0), floor_db=0.0, room_voice_db=0.0,
                             room_sibilant_db=0.0, breath_band=series(0, 36, 14, 20, 0))
    word = [Word("Sol", 1.30, 1.80)]
    problems = find_cut_problems(analysis, word, [[1.32, 3.5]])
    assert len(problems) == 1 and "Sol" in problems[0], problems
    # La inhalación sola, pegada a la vocal, sí pasa: es la de la prueba anterior, con estos niveles.
    analysis = replace(analysis, sibilant_band=series(0, 30, 30, 10, 0), breath_band=series(0, 36, 36, 20, 0))
    assert find_cut_problems(analysis, word, [[1.32, 3.5]]) == []


def test_an_inhale_glued_right_after_the_word_is_not_taken_for_its_ending():
    # X4: como después de «algo.» en IMG_4554, la inhalación arranca apenas se apaga la vocal, sin silencio.
    word = [Word("algo", 1.0, 1.5)]
    inhale = _audio(4.0, [(1.0, 1.5, "voice", QUIET_WORD_GAIN), (1.5, 1.8, "inhale", INHALE_GAIN)])
    assert _excess(inhale, 1.52, 1.56)[1] > 12
    assert find_cut_problems(inhale, word, [[0.5, 1.56]]) == []
    final_s = _audio(4.0, [(1.0, 1.5, "voice", QUIET_WORD_GAIN), (1.5, 1.8, "s", BREATH_GAIN)])
    problems = find_cut_problems(final_s, word, [[0.5, 1.56]])
    assert len(problems) == 1 and "algo" in problems[0], problems


def test_the_s_band_threshold_sits_between_a_faint_hiss_and_a_soft_s():
    # Una palabra suave con una cola de agudos: +10,6 dB no es voz (umbral +12); +16,4 dB sí.
    word = [Word("más", 1.0, 1.6)]
    faint = _audio(4.0, [(1.0, 1.5, "voice", 0.1), (1.5, 1.7, "s", 0.005)])
    soft_s = _audio(4.0, [(1.0, 1.5, "voice", 0.1), (1.5, 1.7, "s", 0.01)])
    assert 9 < _excess(faint, 1.56, 1.60)[1] < 12 < _excess(soft_s, 1.56, 1.60)[1] < 18
    assert find_cut_problems(faint, word, [[0.5, 1.60]]) == []
    assert len(find_cut_problems(soft_s, word, [[0.5, 1.60]])) == 1


def test_a_strong_final_s_is_caught_by_its_own_band_even_without_voice():
    # Como la «-sión» cortada de la v2 (+32 dB de agudos y la banda de la voz quieta): la atrapa solo la banda de la «s».
    analysis = _audio(4.0, [(1.0, 1.5, "voice"), (1.5, 1.7, "s", 0.04)])
    voice, sibilant, _ = _excess(analysis, 1.56, 1.60)
    assert voice < 9 and 20 < sibilant < 40, (voice, sibilant)
    problems = find_cut_problems(analysis, [Word("profesión", 1.0, 1.52)], [[0.5, 1.60]])
    assert len(problems) == 1 and "profesión" in problems[0], problems


def test_a_cut_just_after_an_s_that_already_faded_is_fine():
    # Como «técnicos.» cortado 50 ms después del fin de la transcripción precisa: la «s» se apagó 30 ms antes del corte.
    analysis = _audio(4.0, [(1.0, 1.5, "voice"), (1.5, 1.62, "s", 0.04)])
    assert find_cut_problems(analysis, [Word("técnicos", 1.0, 1.62)], [[0.5, 1.65]]) == []
    assert len(find_cut_problems(analysis, [Word("técnicos", 1.0, 1.62)], [[0.5, 1.60]])) == 1   # adentro de la «s», sí


def test_a_final_s_in_a_noisy_room_is_caught_although_the_total_volume_barely_rises():
    # Como «técnicos.» en EXEN6302: con zumbido de fondo, la «s» sube 24 dB en su banda y 3 dB en el volumen total.
    analysis = _audio(4.0, [(1.0, 1.5, "voice"), (1.5, 1.65, "s", 0.02)], hum=0.03)
    _, sibilant, total = _excess(analysis, 1.56, 1.60)
    assert sibilant > 20 and total < 6, (sibilant, total)
    problems = find_cut_problems(analysis, [Word("técnicos", 1.0, 1.65)], [[0.5, 1.60]])
    assert len(problems) == 1 and "técnicos" in problems[0], problems


def test_a_thump_that_barely_touches_the_voice_band_is_not_a_word():
    # Como el golpe después de «trabajar» (v3): fuerte en los graves y +7 dB en la banda de la voz (umbral +9).
    analysis = _audio(4.0, [(1.0, 1.5, "voice"), (1.6, 1.9, "rumble"), (1.6, 1.9, "tone200", 0.0015)])
    voice, _, total = _excess(analysis, 1.73, 1.77)
    assert 5 < voice < 9 and total > 6, (voice, total)
    assert find_cut_problems(analysis, [Word("trabajar", 1.0, 1.5)], [[0.5, 1.77]]) == []


def test_a_mouth_noise_far_below_the_voice_is_not_speech_but_an_s_glued_to_it_is():
    # IMG_5022 (03/12/2026): the mouth noise before «Con» was 30 dB below the voice and counted as voice
    from voice_analysis import anchored_speech, voice_windows
    # The noise rises 11 dB over the room in the voice band (it counts as sound) and stays 31 dB below the voice
    analysis = _audio(4.0, [(0.5, 0.8, "hiss", 0.4), (1.0, 1.5, "voice"), (1.5, 1.6, "s", 0.02)])
    raw = voice_windows(analysis)
    speech = anchored_speech(analysis, raw)
    assert raw[55:75].any() and not speech[50:80].any(), "el ruido de boca suena, pero no es voz de una palabra"
    assert speech[105:145].all() and speech[152:158].all(), "la voz y la «s» pegada a ella sí"


def _side(analysis, start, end, label="«IMG_1.MOV»", key="a"):
    from join_silences import CutSide
    return CutSide(label, key, analysis, start, end, end - start)


def test_a_join_with_more_than_a_third_of_a_second_of_silence_is_a_warning():
    # Reel «skill»: 12 of 22 joins left 0.4–0.9 s between the voice on one side and the other's
    from join_silences import check_join_silences
    first = _audio(3.0, [(0.5, 1.0, "voice")])
    second = _audio(3.0, [(0.3, 0.6, "hiss", 0.4), (1.0, 1.5, "voice")])   # a mouth noise before the voice
    tight = check_join_silences([_side(first, 0.4, 1.10), _side(second, 0.9, 1.6, "«IMG_2.MOV»", "b")])
    loose = check_join_silences([_side(first, 0.4, 1.30), _side(second, 0.3, 1.6, "«IMG_2.MOV»", "b")])
    assert tight.status == OK and tight.name == "Pausas", tight
    assert loose.status == WARNING and "«IMG_2.MOV»" in loose.detail and "segundo 0.90" in loose.detail, loose
    contiguous = check_join_silences([_side(first, 0.4, 0.8), _side(first, 0.8, 1.6)])
    assert contiguous.status == OK, "dos tramos que se tocan en el mismo crudo no son un corte"


def test_warns_when_the_room_noise_is_close_to_the_voice():
    # S2: EXEN6302 tiene la voz 12 dB sobre el ruido de la habitación; conviene 20 o más.
    speech = [(0.5, 1.5, "voice"), (2.0, 3.0, "voice")]
    quiet, noisy = _audio(4.0, speech), _audio(4.0, speech, hum=0.03)
    assert room_margin_db(quiet) > 25 and 5 < room_margin_db(noisy) < 15, (room_margin_db(quiet), room_margin_db(noisy))
    assert check_room_tone(quiet).status == OK
    warning = check_room_tone(noisy)
    assert warning.status == WARNING and "ruido" in warning.detail, warning


def test_format_and_loudness_follow_the_reel_standard():
    reel = {"width": 1080, "height": 1920, "has_audio": True, "duration": 30.0, "size_bytes": 20 * 1024 * 1024}
    assert check_format(reel).status == OK
    for broken in ({**reel, "width": 1080, "height": 1350}, {**reel, "has_audio": False}, {**reel, "duration": 0.5}):
        assert check_format(broken).status == ERROR, broken
    assert check_loudness(-14.4).status == OK and check_loudness(-11.6).status == OK
    assert check_loudness(-17.0).status == WARNING and check_loudness(-10.5).status == WARNING


def test_ending_must_leave_the_last_word_complete():
    duration = 3.0
    cut_short = _audio(duration, [(0.5, 1.0, "voice"), (2.4, 3.0, "voice")])
    assert len(find_ending_problems(cut_short, duration, [Word("seguime", 2.4, 2.95)])) == 2
    with_air = _audio(duration, [(0.5, 1.0, "voice"), (2.0, 2.5, "voice")])
    assert find_ending_problems(with_air, duration, [Word("seguime", 2.0, 2.5)]) == []


SPEECH_SAMPLE_RATE = 48000
SPEECH_SECONDS = 10
SPEECH_SYLLABLES_PER_SECOND = 3.1
SPEECH_NOISE_LEVEL = 0.02
SPEECH_CLICK_LEVEL = 0.9          # golpes cortos muy por encima del volumen medio, como las «p» de la voz de Guido
LOUDNESS_TEST_TOLERANCE_LU = 0.5


def _write_mono_wav(path, samples, sample_rate=SPEECH_SAMPLE_RATE):
    import wave
    with wave.open(path, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    return path


def _speech_like(seconds=SPEECH_SECONDS, louder_after=None, step_db=0.0, seed=1):
    """Un audio que se comporta como la voz para el volumen: sílabas de ruido que van y vienen (rango de volumen > 0),
    con golpes cortos muy por encima del promedio (picos de 30 dB sobre el volumen, como en #4). Desde louder_after
    segundos suena step_db más fuerte."""
    rng = np.random.default_rng(seed)
    times = np.arange(int(seconds * SPEECH_SAMPLE_RATE)) / SPEECH_SAMPLE_RATE
    syllables = (np.sin(2 * np.pi * SPEECH_SYLLABLES_PER_SECOND * times) > 0.2).astype(float)
    swell = 0.3 + 0.7 * np.sin(2 * np.pi * 0.23 * times) ** 2
    samples = rng.standard_normal(len(times)) * SPEECH_NOISE_LEVEL * syllables * swell
    for second in range(1, int(seconds)):
        start = second * SPEECH_SAMPLE_RATE
        samples[start:start + 48] += SPEECH_CLICK_LEVEL * np.hanning(48)
    if louder_after is not None:
        samples[times >= louder_after] *= 10 ** (step_db / 20)
    return samples


def _decoded_mono(path):
    result = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-ac", "1", "-ar", str(SPEECH_SAMPLE_RATE), "-f", "f32le",
                             "-"], capture_output=True, check=True)
    return np.frombuffer(result.stdout, np.float32)


def _normalize_with(path, audio_filter, output):
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", path, "-af", audio_filter, "-ar", str(SPEECH_SAMPLE_RATE),
                    "-c:a", "aac", "-b:a", "192k", output], check=True)
    return output


def test_two_passes_leave_a_voice_with_high_peaks_at_minus_14_lufs():
    """M25: medir primero y aplicar después una ganancia fija deja en -14 LUFS (±0,5) un audio con picos muy por
    encima de su volumen, como la voz de #4. La pasada única de antes lo dejaba en -18 LUFS."""
    from checks import measure_loudness
    from loudness_normalization import MODE_LIMITED, normalization_for_input
    from reel_contracts import LOUDNORM_FILTER
    with tempfile.TemporaryDirectory() as folder:
        source = _write_mono_wav(os.path.join(folder, "voz.wav"), _speech_like())
        plan = normalization_for_input(["-i", source], "la voz de prueba")
        two_passes = measure_loudness(_normalize_with(source, plan.audio_filter, os.path.join(folder, "dos.m4a")))
        one_pass = measure_loudness(_normalize_with(source, LOUDNORM_FILTER, os.path.join(folder, "una.m4a")))
    assert plan.mode == MODE_LIMITED and plan.limited_db > 10, plan
    assert abs(two_passes - TARGET_LOUDNESS_LUFS) <= LOUDNESS_TEST_TOLERANCE_LU, two_passes
    assert abs(one_pass - TARGET_LOUDNESS_LUFS) > LOUDNESS_TEST_TOLERANCE_LU, ("la pasada única ya llegaba", one_pass)


def test_two_passes_keep_the_difference_between_a_quiet_part_and_a_loud_one():
    """Sin bombeo: con una ganancia fija, lo que suena 10 dB más fuerte sigue sonando 10 dB más fuerte (la pasada única
    sube lo bajo y baja lo alto mientras suena). Con sílabas de un tono (picos que entran sin limitar), la segunda
    pasada es lineal."""
    from loudness_normalization import MODE_LINEAR, normalization_for_input
    step_db, change = 10.0, SPEECH_SECONDS / 2
    times = np.arange(SPEECH_SECONDS * SPEECH_SAMPLE_RATE) / SPEECH_SAMPLE_RATE
    syllables = (np.sin(2 * np.pi * SPEECH_SYLLABLES_PER_SECOND * times) > 0.2).astype(float)
    voice = 0.01 * np.sin(2 * np.pi * 300 * times) * syllables
    voice[times >= change] *= 10 ** (step_db / 20)
    with tempfile.TemporaryDirectory() as folder:
        source = _write_mono_wav(os.path.join(folder, "voz.wav"), voice)
        plan = normalization_for_input(["-i", source], "la voz de prueba")
        output = _decoded_mono(_normalize_with(source, plan.audio_filter, os.path.join(folder, "dos.m4a")))
    middle = int(change * SPEECH_SAMPLE_RATE)
    margin = SPEECH_SAMPLE_RATE // 2

    def loud_over_quiet(samples):
        quiet, loud = samples[margin:middle - margin], samples[middle + margin:len(voice) - margin]
        return 20 * np.log10(np.sqrt(np.mean(loud ** 2)) / np.sqrt(np.mean(quiet ** 2)))
    before, after = loud_over_quiet(voice), loud_over_quiet(output)
    assert plan.mode == MODE_LINEAR, plan
    assert abs(after - before) <= 0.2, f"la diferencia pasó de {before:.2f} a {after:.2f} dB (bombeo)"


def test_the_peak_limiter_does_not_move_the_voice_against_the_video():
    """El limitador mira 5 ms adelante; latency=true lo compensa: cada golpe queda en su lugar (a menos de 1 ms) y el
    audio dura lo mismo, así la voz no se corre respecto del video."""
    from loudness_normalization import normalization_for_input
    with tempfile.TemporaryDirectory() as folder:
        source = _write_mono_wav(os.path.join(folder, "voz.wav"), _speech_like())
        plan = normalization_for_input(["-i", source], "la voz de prueba")
        output = os.path.join(folder, "dos.wav")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", source, "-af", plan.audio_filter, "-ar",
                        str(SPEECH_SAMPLE_RATE), "-c:a", "pcm_f32le", output], check=True)
        samples = _decoded_mono(output)
    assert abs(len(samples) - SPEECH_SECONDS * SPEECH_SAMPLE_RATE) <= 1, len(samples)
    window = SPEECH_SAMPLE_RATE // 20
    for second in (1, 5, 9):
        start = second * SPEECH_SAMPLE_RATE - window
        peak = (start + int(np.argmax(np.abs(samples[start:start + 2 * window])))) / SPEECH_SAMPLE_RATE
        assert abs(peak - (second + 24 / SPEECH_SAMPLE_RATE)) < 0.001, (second, peak)


def test_loudness_of_silence_falls_back_to_one_pass_and_says_so():
    from loudness_normalization import MODE_ONE_PASS, normalization_for_input
    from reel_contracts import LOUDNORM_FILTER
    with tempfile.TemporaryDirectory() as folder:
        source = _write_mono_wav(os.path.join(folder, "silencio.wav"), np.zeros(2 * SPEECH_SAMPLE_RATE))
        plan = normalization_for_input(["-i", source], "el silencio")
    assert plan.mode == MODE_ONE_PASS and plan.audio_filter == LOUDNORM_FILTER, plan
    assert "silencio" in plan.describe(), plan.describe()


def _synthetic_video(folder, name, voiced_spans=(), size=(1080, 1920), with_audio=True, duration=2.0):
    """Video real (H.264) con un tono que hace de voz en los tramos dados; sin pista de audio si with_audio es False."""
    path = os.path.join(folder, name)
    width, height = size
    command = [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s={width}x{height}:d={duration}:r=25"]
    if with_audio:
        voiced = "+".join(f"between(t,{start},{end})" for start, end in voiced_spans) or "0"
        command += ["-f", "lavfi", "-i", f"sine=frequency=220:duration={duration}",
                    "-af", f"volume='if({voiced},1,0)':eval=frame", "-map", "0:v", "-map", "1:a", "-c:a", "aac"]
    else:
        command += ["-an"]
    command += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-t", str(duration), path]
    subprocess.run(command, check=True)
    return path


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as json_file:
        json.dump(data, json_file)


def _write_cuts_list(reel_path, source_path, words, segments, suffix=CUTS_MANIFEST_SUFFIX):
    """<reel>.cuts.json (o con otro sufijo) con rutas relativas a la lista, y la transcripción del crudo al lado del
    crudo."""
    words_path = os.path.splitext(source_path)[0] + WORDS_SUFFIX
    _write_json(words_path, [{"word": text, "start": start, "end": end} for text, start, end in words])
    folder = os.path.dirname(reel_path)
    _write_json(os.path.splitext(reel_path)[0] + suffix,
                {"fuente": os.path.relpath(source_path, folder), "transcripcion_fuente": os.path.relpath(words_path, folder),
                 "segmentos": segments})


def _git_bash_path(path):
    """C:\\Users\\x → /c/Users/x, como escribe las rutas Claude en Git Bash (en Mac y Linux queda igual)."""
    if os.name != "nt":
        return path
    text = path.replace("\\", "/")
    return f"/{text[0].lower()}{text[2:]}"


def _home_temporary_folder():
    """Carpeta temporal dentro del home: los casos con $HOME, ${HOME} y $env:USERPROFILE la necesitan."""
    home = os.path.expanduser("~")
    temporary = tempfile.gettempdir()
    inside_home = os.path.normcase(os.path.abspath(temporary)).startswith(os.path.normcase(home))
    return tempfile.TemporaryDirectory(dir=temporary if inside_home else home, prefix="slate_prueba_")


def _hook(command, folder, shell="Bash"):
    return run({"tool_name": shell, "tool_input": {"command": command}, "cwd": folder})


def test_finds_the_video_in_every_way_of_writing_the_upload():
    with _home_temporary_folder() as root:
        project = os.path.join(root, "proyecto")
        reels = os.path.join(project, "3 Edited", "X")
        plain = os.path.join(root, "videos")
        for folder in (reels, plain):
            os.makedirs(folder)
        for path in (os.path.join(reels, "reel.mp4"), os.path.join(reels, "2026_reel.mp4"), os.path.join(plain, "reel.mp4")):
            open(path, "wb").close()   # para encontrar el video alcanza con que exista: acá no se verifica
        target = os.path.join(reels, "reel.mp4")
        bash_reels = _git_bash_path(reels)
        under_home = os.path.relpath(reels, os.path.expanduser("~"))
        bash_under_home = under_home.replace(os.sep, "/")
        upload = f"{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload"
        cases = [
            ("Bash", f'cd "{bash_reels}" && {upload} reel.mp4 --title v1', target),
            ("Bash", f'PY={KIT_PYTHON}; H={KIT_TOOLS}; $PY $H/reloop.py upload "3 Edited/X/reel.mp4" --title v1', target),
            ("Bash", f'cd "{bash_reels}" && {upload} 2026_reel.mp4 --title v1', os.path.join(reels, "2026_reel.mp4")),
            ("Bash", f'cd "{bash_reels}" && {upload} --title=v1 reel.mp4', target),
            ("Bash", f'cd "{bash_reels}" && {upload} --transcript=reel.words.json reel.mp4 --title v1', target),
            ("Bash", f'{upload} --script-id 20261224-090000 "3 Edited/X/reel.mp4" --title v1', target),
            ("Bash", f'{upload} "3 Edited/X/reel.mp4" --title v1 --script-id=20261224-090000', target),
            ("Bash", f'{upload} --pauses a.pauses.json b.pauses.json --script-id 20261224-090000 --title v1 "3 Edited/X/reel.mp4"', target),
            ("Bash", f'{upload} "$HOME/{bash_under_home}/reel.mp4" --title v1', target),
            ("Bash", f'{upload} "${{HOME}}/{bash_under_home}/reel.mp4" --title v1', target),
            ("Bash", f'Reloop={KIT_TOOLS}/reloop.py; cd "{bash_reels}" && {KIT_PYTHON} "$Reloop" upload reel.mp4 --title v1', target),
            ("Bash", f'cd {KIT_TOOLS} && {KIT_PYTHON} -m reloop upload "{bash_reels}/reel.mp4" --title v1', target),
            ("Bash", f'(cd "{bash_reels}" && {upload} reel.mp4 --title v1)', target),
            ("Bash", f'V="{bash_reels}/reel.mp4"; {upload} "$V" --title v1', target),
            ("Bash", f'cd "{bash_reels}" && {upload} \\\n  reel.mp4 --title v1 2>&1 | tail -1', target),
            ("Bash", f'{KIT_PYTHON} {KIT_TOOLS}/scale.py make tablero pedido-1 --video "{bash_reels}/reel.mp4"', target),
        ]
        if os.name == "nt":
            powershell_upload = f'& {POWERSHELL_PYTHON} "{POWERSHELL_TOOLS}\\reloop.py" upload'
            cases += [
                ("PowerShell", f'{powershell_upload} "{target}" --title "v1"', target),
                ("PowerShell", f'cd {plain}; {powershell_upload} reel.mp4 --title "v1"', os.path.join(plain, "reel.mp4")),
                ("PowerShell", f'Set-Location -Path "{reels}"; {powershell_upload} reel.mp4', target),
                ("PowerShell", f'Push-Location "{reels}"; {powershell_upload} reel.mp4', target),
                ("PowerShell", f'{powershell_upload} "$env:USERPROFILE\\{under_home}\\reel.mp4"', target),
                ("PowerShell", f'{powershell_upload} "3 Edited\\X\\reel.mp4"', target),
                ("PowerShell", f'$reloop = "{POWERSHELL_TOOLS}\\reloop.py"; & {POWERSHELL_PYTHON} $reloop upload "{target}"', target),
            ]
        for shell, command, expected in cases:
            uploads = find_uploads(command, project, powershell=shell == "PowerShell")
            assert len(uploads) == 1, f"{shell}: esperaba una subida y encontré {len(uploads)} en {command!r}"
            found = uploads[0]
            assert found.problem is None and os.path.samefile(found.video, expected), f"{shell}: {command!r} → {found}"


def test_powershell_location_accepts_both_path_separators_before_upload():
    with tempfile.TemporaryDirectory() as folder:
        target = os.path.join(folder, "3 Edited", "X", "reel.mp4")
        os.makedirs(os.path.dirname(target))
        open(target, "wb").close()
        command = r"Set-Location '.\3 Edited/X'; python reloop.py upload reel.mp4"
        uploads = find_uploads(command, folder, powershell=True)
        assert len(uploads) == 1 and uploads[0].problem is None and os.path.samefile(uploads[0].video, target), (
            "ERROR: el verificador perdió la carpeta de PowerShell al mezclar separadores. "
            "POR QUÉ: impediría verificar el video desde su carpeta de trabajo. "
            "CÓMO: revisá _change_directory en verification/pre_upload_hook.py.")


def test_blocks_uploads_whose_video_it_cannot_find():
    with tempfile.TemporaryDirectory() as folder:
        open(os.path.join(folder, "reel.mp4"), "wb").close()
        upload = f"{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload"
        commands = [
            f'for f in *.mp4; do {upload} "$f" --title v1; done',             # el video sale de un bucle
            f'{upload} no_existe.mp4 --title v1',                                 # el archivo no está
            f'{upload} --title v1',                                               # falta el video
            f'{upload} "reel.mp4 --title v1',                                     # comillas sin cerrar
            f'cd "$CARPETA_SIN_DEFINIR" && {upload} reel.mp4',                    # no se sabe en qué carpeta está
            '"$RELOOP_SIN_DEFINIR" upload reel.mp4 --title v1',                      # no se sabe qué script sube
            f'{KIT_PYTHON} {KIT_TOOLS}/scale.py make tablero pedido-1',         # scale.py arma y sube sin verificar
        ]
        for command in commands:
            uploads = find_uploads(command, folder)
            assert uploads and all(found.problem for found in uploads), f"{command!r} → {uploads}"
            exit_code, message = _hook(command, folder)
            assert exit_code == EXIT_BLOCK and "bloqueada" in message, f"{command!r} → {exit_code}"


def test_lets_through_commands_that_do_not_upload():
    with tempfile.TemporaryDirectory() as folder:
        open(os.path.join(folder, "reel.mp4"), "wb").close()
        commands = ["ls -la", f"echo {KIT_TOOLS}/reloop.py upload reel.mp4", 'grep -n "reloop.py upload" CLAUDE.md',
                    'git commit -m "upload el reloop nuevo"', f"{KIT_PYTHON} {KIT_TOOLS}/reloop.py list",
                    f"{KIT_PYTHON} {KIT_TOOLS}/scale.py join tablero pedido-1 --output base.mp4"]
        for command in commands:
            assert _hook(command, folder) == (EXIT_ALLOW, ""), command


def test_version_review_blocks_upload_until_the_actual_reel_has_timed_evidence():
    from pathlib import Path
    from reel_contracts import video_digest
    from review_fixture import case
    from visual_narrative.accessibility import captions_path, include_subtitles, subtitles
    from visual_narrative.media import proof_path
    from visual_narrative.plan import AUTONOMY, story_path
    from visual_narrative.review import capture_reading

    with tempfile.TemporaryDirectory() as folder:
        version = os.path.join(folder, "3 Edited", "Ejemplo", "hook-1", "v2b")
        os.makedirs(version)
        reel = _synthetic_video(version, "reel_v2b.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(reel, reel, GOOD_REEL_WORDS, [[0.0, 2.0]])
        command = f'{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload "{reel}" --title v2b --skill reel'
        results, sheet = verify_reel(reel)
        assert os.path.isfile(sheet)
        assert any(item.status == ERROR and "reel_v2b.review.json" in item.detail for item in results)
        code, message = _hook(command, folder)
        assert code == EXIT_BLOCK and "mismo MP4" in message, message

        report = os.path.join(version, "review", "reel_v2b.review.json")
        observations = ("hook", "legibility", "motion", "rhythm", "composition", "fidelity", "sound", "closing")
        criteria = {key: {"at": 0.5, "evidence": f"Se comprobó {key} en la primera palabra.", "deductions": []}
                    for key in observations}
        criteria["sound"]["listened"] = True
        from review_fixture import audience_review
        evidence = audience_review(duration=2)
        evidence["arc"] = []
        evidence["first_view"].pop("three")
        _write_json(report, {**evidence, "video_sha256": video_digest(reel), "reviewer": {"editorial": "Editor", "realization": "Editor"},
                             "criteria": criteria})
        code, message = _hook(command, folder)
        assert code == EXIT_BLOCK and "story.json" in message, message

        plan, first, reviewed = case()
        plan["hooks"][0]["spoken"] = "hola"
        _write_json(story_path(reel), plan)
        proof = proof_path(reel, AUTONOMY)
        proof.parent.mkdir(exist_ok=True)
        subprocess.run([FFMPEG, "-v", "error", "-i", reel, "-c:v", "copy", "-an", str(proof)], check=True)
        first["source_sha256"] = video_digest(proof)
        digest = capture_reading(reel, first, 2)
        transcript = Path(reel).with_suffix(WORDS_SUFFIX)
        captions = json.loads(transcript.read_text(encoding="utf-8"))
        captions_path(reel).write_text(subtitles(captions, 2), encoding="utf-8")
        # The test tone is entirely synthetic, without a camera or recorded human voice.
        Path(version, "project.txt").write_text(f"voz: generada | {video_digest(reel)}\n", encoding="utf-8")
        reviewed["listening"] = {"at": 1.2, "comparison": "El segundo tono conserva la altura del primero.",
                                 "mono": "Ambos ataques del tono siguen presentes en mono."}
        reviewed["narrative"].update(reading_sha256=digest, plan_sha256=video_digest(story_path(reel)),
                                     autonomy_sha256=first["source_sha256"])
        _write_json(report, {**evidence, **reviewed, "video_sha256": video_digest(reel), "criteria": criteria})
        code, message = _hook(command, folder)
        assert code == EXIT_BLOCK and "subtítulos" in message and "MP4" in message, message

        include_subtitles(reel, transcript, 2, FFMPEG)
        Path(version, "project.txt").write_text(f"voz: generada | {video_digest(reel)}\n", encoding="utf-8")
        _write_json(report, {**evidence, **reviewed, "video_sha256": video_digest(reel), "criteria": criteria})
        code, message = _hook(command, folder)
        assert code == EXIT_ALLOW, message
        assert video_digest(proof.parent.parent / "primera-mirada.json") == digest
        alternate = os.path.join(version, "consulta.words.json")
        _write_json(alternate, [{"word": "Te", "start": .2, "end": .8},
                                {"word": "preguntan", "start": 1., "end": 1.4}])
        results, _ = verify_reel(reel, transcription_path=alternate, director_sheets=False)
        assert any(item.status == ERROR and "preguntan" in item.detail for item in results)
        code, message = _hook(f'{command} --transcript "{alternate}"', folder)
        assert code == EXIT_BLOCK and "preguntan" in message, message
        _synthetic_video(version, "reel_v2b.mp4", GOOD_REEL_SPANS, duration=2.04)
        code, message = _hook(command, folder)
        assert code == EXIT_BLOCK and "MP4" in message and "reel_v2b.review.json" in message, message


def test_blocks_a_cut_reel_and_lets_good_reels_and_other_formats_through():
    with tempfile.TemporaryDirectory() as folder:
        _synthetic_video(folder, "cortado.mp4", CUT_REEL_SPANS)
        good = _synthetic_video(folder, "bien.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(good, good, GOOD_REEL_WORDS, [[0.0, 2.0]])
        _synthetic_video(folder, "carrusel.mp4", GOOD_REEL_SPANS, size=(1080, 1350))
        _synthetic_video(folder, "horizontal.mp4", GOOD_REEL_SPANS, size=(1920, 1080))
        _synthetic_video(folder, "historias.mp4", with_audio=False)
        cases = [("cortado.mp4", "", EXIT_BLOCK), ("bien.mp4", "--skill reel", EXIT_ALLOW),
                 ("carrusel.mp4", "--skill carrusel-podcast", EXIT_ALLOW), ("horizontal.mp4", "--skill podcast", EXIT_ALLOW),
                 ("historias.mp4", "--skill historias", EXIT_ALLOW), ("carrusel.mp4", "--skill reel", EXIT_BLOCK)]
        for name, options, expected in cases:
            command = f'{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload "{os.path.join(folder, name)}" --title v1 {options}'
            exit_code, message = _hook(command, folder)
            assert exit_code == expected, f"{name} {options}: esperaba {expected} y dio {exit_code}\n{message}"
        results, sheet = verify_reel(good)
        assert os.path.exists(sheet)
        assert {result.name: result.status for result in results}["Formato"] == OK
        sheet_note = {result.name: result.detail for result in results}["Cuadros"]
        assert "en rojo" in sheet_note and "precaución de arriba en amarillo" in sheet_note, sheet_note


def test_a_reel_without_its_cuts_list_is_blocked_unless_the_list_says_why():
    with tempfile.TemporaryDirectory() as folder:
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_json(os.path.join(folder, "reel" + WORDS_SUFFIX),
                    [{"word": text, "start": start, "end": end} for text, start, end in GOOD_REEL_WORDS])
        command = f'{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload "{reel}" --title v1'
        cuts_list = os.path.splitext(reel)[0] + CUTS_MANIFEST_SUFFIX
        exit_code, message = _hook(command, folder)
        assert exit_code == EXIT_BLOCK and "lista de cortes" in message, message
        _write_json(cuts_list, {MANIFEST_UNVERIFIABLE_KEY: "variante armada con piezas de varias versiones"})
        assert _hook(command, folder) == (EXIT_ALLOW, "")
        for broken in ({"fuente": "reel.mp4", "transcripcion_fuente": "reel.words.json", "segmentos": [{"start": 0, "end": 1}]},
                       {"fuente": "reel.mp4", "transcripcion_fuente": "reel.words.json", "segmentos": None},
                       [[0, 1]]):
            _write_json(cuts_list, broken)
            exit_code, message = _hook(command, folder)
            assert exit_code == EXIT_BLOCK and "Cortes" in message, f"{broken} → {exit_code}\n{message}"


def test_blocks_a_reel_that_cannot_be_verified():
    with tempfile.TemporaryDirectory() as folder:
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_json(os.path.splitext(reel)[0] + CUTS_MANIFEST_SUFFIX, {MANIFEST_UNVERIFIABLE_KEY: "prueba"})
        _write_json(os.path.join(folder, "reel" + WORDS_SUFFIX), [{"word": "hola", "start": None, "end": None}])
        exit_code, message = _hook(f'{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload "{reel}" --title v1', folder)
        assert exit_code == EXIT_BLOCK and "No pude verificar" in message, message


def test_verify_reel_reads_the_cuts_list_next_to_the_reel_with_paths_relative_to_it():
    with tempfile.TemporaryDirectory() as folder:
        raw_folder = os.path.join(folder, "2 Raw")
        reel_folder = os.path.join(folder, "3 Edited", "X")
        os.makedirs(raw_folder)
        os.makedirs(reel_folder)
        raw = _synthetic_video(raw_folder, "crudo.mp4", [(1.0, 1.62)], duration=4.0)
        reel = _synthetic_video(reel_folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(reel, raw, [("trabajo", 1.0, 1.5)], [[0.5, 1.58]])   # el tramo se come el final de «trabajo»
        cuts = {result.name: result for result in verify_reel(reel)[0]}["Cortes"]
        assert cuts.status == ERROR and "trabajo" in cuts.detail, cuts
        _write_cuts_list(reel, raw, [("trabajo", 1.0, 1.5)], [[0.5, 1.95]])   # con aire después de la voz
        results, sheet = verify_reel(reel)
        statuses = {result.name: result.status for result in results}
        assert statuses["Cortes"] == OK and statuses["Ruido"] == OK, statuses
        assert sheet == os.path.join(reel_folder, REVIEW_FOLDER, "reel" + CONTACT_SHEET_SUFFIX) and os.path.exists(sheet)


def test_the_upload_hook_requires_a_canonical_cuts_list_even_when_a_retired_name_exists():
    with tempfile.TemporaryDirectory() as folder:
        raw = _synthetic_video(folder, "crudo.mp4", [(1.0, 1.62)], duration=4.0)
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(reel, raw, [("trabajo", 1.0, 1.5)], [[0.5, 1.95]], suffix=".cortes.json")
        cuts = {result.name: result for result in verify_reel(reel)[0]}["Cortes"]
        assert cuts.status == ERROR and "reel.cuts.json" in cuts.detail, cuts
        exit_code, message = _hook(f'{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload "{reel}" --title v1', folder)
        assert exit_code == EXIT_BLOCK and "reel.cuts.json" in message, message
        _write_cuts_list(reel, raw, [("trabajo", 1.0, 1.5)], [[0.5, 1.95]])
        assert {result.name: result.status for result in verify_reel(reel)[0]}["Cortes"] == OK


def test_the_cuts_list_of_several_sources_is_read_one_piece_per_raw():
    from reel_contracts import (cut_times_in_video, is_multi_source_manifest, manifest_pieces,
                                rebase_cuts_manifest)
    single = {"fuente": "crudo.mp4", "transcripcion_fuente": "crudo.words.json", "segmentos": [[0, 2], [3, 4.5], [6, 7]]}
    assert cut_times_in_video(single) == [2, 3.5], "con una fuente, los tramos uno detrás de otro, como siempre"
    assert manifest_pieces(single)[0]["duracion"] == 4.5
    several = {"piezas": [{"fuente": "a.MOV", "transcripcion_fuente": "a.words.json", "segmentos": [[1, 2], [3, 4]],
                           "duracion": 2.05},
                          {"fuente": "b.MOV", "transcripcion_fuente": "b.words.json", "segmentos": [[0.5, 1.5]],
                           "duracion": 1.0}]}
    assert is_multi_source_manifest(several)
    assert [round(time, 6) for time in cut_times_in_video(several)] == [1.0, 2.05], "el de adentro y la unión"
    rebased = rebase_cuts_manifest(several, os.path.join("p", "3 Edited", "X"), os.path.join("p", "3 Edited", "X", "v"))
    assert [piece["fuente"] for piece in rebased["piezas"]] == ["../a.MOV", "../b.MOV"], rebased
    assert several["piezas"][0]["fuente"] == "a.MOV", "no toca la lista original"


def test_pieces_cannot_double_as_metadata_in_other_cuts_list_formats():
    from checks import load_cuts_manifest

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "reel.cuts.json")
        for manifest in (
            {"fuente": "crudo.mp4", "transcripcion_fuente": "crudo.words.json", "segmentos": [[0, 2]],
             "piezas": [{"video": "pieces/hook_v1.mp4", "lista": "pieces/hook_v1.cuts.json"}]},
            {MANIFEST_UNVERIFIABLE_KEY: "unido de varios clips", "piezas": ["IMG_5028_cut", "IMG_5022_cut"]},
        ):
            _write_json(path, manifest)
            try:
                load_cuts_manifest(path)
            except ValueError as error:
                assert "piezas" in str(error) and "reel.cuts.json" in str(error), error
            else:
                raise AssertionError(f"Se aceptó una lista de cortes ambigua: {manifest}")


def test_verify_reel_checks_every_cut_of_every_piece_of_a_reel_joined_from_several_raws():
    with tempfile.TemporaryDirectory() as folder:
        first_raw = _synthetic_video(folder, "IMG_1.mp4", [(1.0, 1.62)], duration=4.0)
        second_raw = _synthetic_video(folder, "IMG_2.mp4", [(0.5, 0.9)], duration=2.0)
        for raw, word in ((first_raw, ("trabajo", 1.0, 1.5)), (second_raw, ("hola", 0.5, 0.8))):
            _write_json(os.path.splitext(raw)[0] + WORDS_SUFFIX, [{"word": word[0], "start": word[1], "end": word[2]}])
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        cuts_list = os.path.splitext(reel)[0] + CUTS_MANIFEST_SUFFIX

        def write(first_end):
            _write_json(cuts_list, {"piezas": [
                {"fuente": "IMG_1.mp4", "transcripcion_fuente": "IMG_1.words.json", "segmentos": [[0.5, first_end]],
                 "duracion": round(first_end - 0.5, 3)},
                {"fuente": "IMG_2.mp4", "transcripcion_fuente": "IMG_2.words.json", "segmentos": [[0.3, 1.2]],
                 "duracion": 0.9}]})

        write(1.58)   # the first piece eats the end of «trabajo»
        by_name = {result.name: result for result in verify_reel(reel, director_sheets=False)[0]}
        cuts = by_name["Cortes"]
        assert cuts.status == ERROR and "pieza 1 («IMG_1.mp4»)" in cuts.detail and "segundo 1.08 del video" in cuts.detail, cuts
        exit_code, message = _hook(f'{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload "{reel}" --title v1', folder)
        assert exit_code == EXIT_BLOCK and "trabajo" in message, message
        write(1.95)   # with air after the voice
        by_name = {result.name: result for result in verify_reel(reel, director_sheets=False)[0]}
        assert by_name["Cortes"].status == OK and "2 tramos de 2 piezas (1 uniones)" in by_name["Cortes"].detail, by_name["Cortes"]
        assert by_name["Ruido"].status == OK and "más ruidoso" in by_name["Ruido"].detail, by_name["Ruido"]
        _write_json(cuts_list, {"piezas": [{"fuente": "IMG_1.mp4", "transcripcion_fuente": "IMG_1.words.json",
                                            "segmentos": [[0.5, 1.95]]}]})   # without «duracion»
        broken = {result.name: result for result in verify_reel(reel, director_sheets=False)[0]}["Cortes"]
        assert broken.status == ERROR and "duracion" in broken.detail, broken


def test_a_raw_with_several_pieces_is_decoded_and_analysed_only_once():
    import checks
    with tempfile.TemporaryDirectory() as folder:
        first_raw = _synthetic_video(folder, "IMG_1.mp4", [(1.0, 1.62)], duration=4.0)
        second_raw = _synthetic_video(folder, "IMG_2.mp4", [(0.5, 0.9)], duration=2.0)
        for raw, word in ((first_raw, ("trabajo", 1.0, 1.5)), (second_raw, ("hola", 0.5, 0.8))):
            _write_json(os.path.splitext(raw)[0] + WORDS_SUFFIX, [{"word": word[0], "start": word[1], "end": word[2]}])
        cuts_list = os.path.join(folder, "reel" + CUTS_MANIFEST_SUFFIX)
        first_piece = {"fuente": "IMG_1.mp4", "transcripcion_fuente": "IMG_1.words.json", "segmentos": [[0.5, 1.95]],
                       "duracion": 1.45}
        second_piece = {"fuente": "IMG_2.mp4", "transcripcion_fuente": "IMG_2.words.json", "segmentos": [[0.3, 1.2]],
                        "duracion": 0.9}
        # Five pieces of IMG_1 (one spelled with a different path) and one of IMG_2: two raws, two decodes.
        same_raw_other_spelling = dict(first_piece, fuente=os.path.join(".", "IMG_1.mp4"))
        _write_json(cuts_list, {"piezas": [first_piece, first_piece, second_piece, first_piece, same_raw_other_spelling,
                                           first_piece]})
        decoded_sources = []
        real_load_mono = checks.load_mono

        def counting_load_mono(source, *args, **kwargs):
            decoded_sources.append(os.path.basename(source))
            return real_load_mono(source, *args, **kwargs)

        checks.load_mono = counting_load_mono
        try:
            results = checks.check_cuts_and_room(cuts_list)
        finally:
            checks.load_mono = real_load_mono
        assert sorted(decoded_sources) == ["IMG_1.mp4", "IMG_2.mp4"], decoded_sources
        cuts, pauses, room = results
        assert cuts.status == OK and "6 tramos de 6 piezas" in cuts.detail, cuts
        assert pauses.name == "Pausas", pauses
        assert room.name == "Ruido" and "más ruidoso" in room.detail, room


def test_the_motion_strips_also_stop_at_every_join_between_pieces():
    from review_sheets import cut_moments
    with tempfile.TemporaryDirectory() as folder:
        cuts = os.path.join(folder, "reel" + CUTS_MANIFEST_SUFFIX)
        _write_json(cuts, {"piezas": [
            {"fuente": "a.MOV", "transcripcion_fuente": "a.words.json", "segmentos": [[1, 2], [3, 4]], "duracion": 2.0},
            {"fuente": "b.MOV", "transcripcion_fuente": "b.words.json", "segmentos": [[0, 1]], "duracion": 1.0}]})
        assert [moment.frame for moment in cut_moments(cuts, 25)] == [25, 50]
        _write_json(cuts, {"piezas": [{"fuente": "a.MOV", "segmentos": [None], "duracion": 2.0}]})
        assert cut_moments(cuts, 25) == [], "una lista rota no tiene tiras de cortes (el chequeo «Cortes» lo dice)"



def test_a_reel_without_reports_needs_an_explicit_manual_layer_review():
    with tempfile.TemporaryDirectory() as folder:
        video = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(video, video, GOOD_REEL_WORDS, [[0.0, 2.0]])
        results, _ = verify_reel(video, director_sheets=False)
        assert any(result.name == "Capas" and result.status == WARNING for result in results), (
            "ERROR: sin informes no se solicita revisar las capas. POR QUÉ: se puede entregar una versión incompleta. "
            "CÓMO: avisá en verification/checks.py cuando no haya informes del video ni de las piezas.")


def test_kinetic_delivery_checks_actual_export_cuts_and_requested_artwork():
    from kinetic_delivery import check_delivery, project_requirements
    from reel_contracts import video_digest
    from layout_checks import load_layout

    with tempfile.TemporaryDirectory() as folder:
        video = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project:
            project.write("estilo: kinetic\nrecurso: Contrato\n")
        kinetic, required = project_requirements(video)
        assert kinetic and required == ["contrato"]
        path = os.path.join(folder, "reel.layout.json")
        graphic = _element("prop-0001", "graphic", "Contrato", {25: (200, 500, 270, 620), 26: (204, 500, 274, 620)})
        _write_json(path, {"schema": LAYOUT_SCHEMA, "size": [1080, 1920], "fps": 25, "frame_count": 50,
                           "elements": [graphic], "camera_motion": True, "transition_times": [1.0],
                           "video_sha256": video_digest(video)})
        layout = load_layout(path)
        manifest = {"segmentos": [[0, 1], [2, 3]]}
        _sound_record(folder, [(1, "pop", "interface", "medium", -6)])

        def errors(record, artwork=required):
            return [item.detail for item in check_delivery(video, record, manifest, artwork) if item.status == ERROR]

        assert not errors(layout)
        linked = replace(layout, elements=(replace(layout.elements[0], scene="acta → ley → pdf"),))
        assert not errors(linked, ["acta", "ley", "pdf"])
        assert errors(linked, ["leyes"])
        assert errors(None)
        assert errors(replace(layout, transitions=()))
        assert errors(layout, ["robotito que saluda"])
        for label in ("objeto pixel «auto»", "robotito de la escena pixel", "cronómetro"):
            animated = replace(layout, elements=(replace(layout.elements[0], label=label),))
            assert any("Blender" in detail for detail in errors(animated, []))
            # The rejected extrusion cannot be approved by renaming its track.
            assert errors(replace(animated, blender={"pixel": [25, 26]}), [])
        _sound_record(folder, [(0.2, "click", "interface", "subtle", -12)])
        assert not errors(layout)  # Speech can carry a cut without a second sound.
        _sound_record(folder, [(0.2, "click", "interface", "subtle", -12), (0.3, "pop", "interface", "subtle", -12)])
        assert any(item.status == WARNING for item in check_delivery(video, layout, manifest, required))
        _sound_record(folder, [(start, "click", "interface", "subtle", -12) for start in (1.8, .2, .3, 1.9)])
        close = [item for item in check_delivery(video, layout, manifest, required) if item.status == WARNING]
        assert len(close) == 2  # Exactly 1.5 s between the two pairs is acceptable.
        _sound_record(folder, [(start, "click", "interface", "subtle", -12) for start in (1.0, .2, .6)])
        close = [item.detail for item in check_delivery(video, layout, manifest, required) if item.status == WARNING]
        assert len(close) == 3 and any("0.20 y 1.00" in detail for detail in close), close
        _sound_record(folder, [])
        assert errors(layout)
        _synthetic_video(folder, "reel.mp4")
        assert any("MP4" in detail for detail in errors(layout))


def test_kinetic_project_cannot_drop_its_layout():
    with tempfile.TemporaryDirectory() as folder:
        video = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(video, video, GOOD_REEL_WORDS, [[0.0, 2.0]])
        with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project:
            project.write("estilo: kinetic\n")
        results, _ = verify_reel(video, director_sheets=False)
        assert any(item.status == ERROR and ".layout.json" in item.detail for item in results)
        os.remove(os.path.join(folder, "project.txt"))
        _sound_record(folder, [(0.2, "pop", "interface", "subtle", -12)])
        results, _ = verify_reel(video, director_sheets=False)
        assert any(item.status == ERROR and ".layout.json" in item.detail for item in results), results
        assert not any(item.status == WARNING and item.name == "Capas" for item in results), results


def test_a_kinetic_export_requires_its_digest_and_mix_even_if_a_layer_is_optional():
    from reel_contracts import video_digest

    with tempfile.TemporaryDirectory() as folder:
        video = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(video, video, GOOD_REEL_WORDS, [[0.0, 2.0]])
        layout_path = os.path.join(folder, "reel.layout.json")
        layout = {"schema": LAYOUT_SCHEMA, "size": [1080, 1920], "fps": 25, "frame_count": 50,
                  "elements": [], "camera_motion": False, "transition_times": []}
        _write_json(layout_path, layout)
        results, _ = verify_reel(video, director_sheets=False)
        assert any(item.name == "Dirección kinética" and item.status == ERROR and ".layout.json" in item.detail
                   for item in results), results

        _write_json(layout_path, dict(layout, video_sha256=video_digest(video)))
        with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project:
            project.write("estilo: kinetic\nexcepcion: layers.missing | sin efectos para preservar la voz\n")
        results, _ = verify_reel(video, director_sheets=False)
        assert any(item.status == ERROR and ".sound.json" in item.detail for item in results), results
        _sound_record(folder, [])
        results, _ = verify_reel(video, director_sheets=False)
        assert not any(item.status == ERROR and ".sound.json" in item.detail for item in results), results


def test_kinetic_layers_are_checked_on_the_finished_reel():
    with tempfile.TemporaryDirectory() as folder:
        video = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        layout_path = os.path.join(folder, "reel.layout.json")
        text = _element("text-0001", "text", "Hola", {0: (340, 400, 540, 490), 1: (342, 400, 542, 490)})
        graphic = _element("prop-0002", "graphic", "Icono", {4: (210, 700, 300, 810), 5: (210, 710, 300, 820)})
        layout = {"schema": LAYOUT_SCHEMA, "size": [1080, 1920], "fps": 25, "frame_count": 50,
                  "elements": [text, graphic], "camera_motion": True, "transition_times": []}
        for missing in ("cámara", "texto", "gráfico", "solo trazos", "sonido", None):
            current = json.loads(json.dumps(layout))
            current["camera_motion"] = missing != "cámara"
            if missing == "solo trazos":
                current["elements"][1].update(id="accent-0002", label="trazo de énfasis")
                missing = "gráfico animado"
            if missing in ("texto", "gráfico"):
                boxes = current["elements"][int(missing == "gráfico")]["boxes"]
                boxes[1][1:] = boxes[0][1:]
            _write_json(layout_path, current)
            _sound_record(folder, [] if missing == "sonido" else [(0.2, "pop", "interface", "subtle", -18)])
            results, _ = verify_reel(video, director_sheets=False)
            expected = ERROR if missing else OK
            assert any(result.name == "Capas" and result.status == expected and (missing or "") in result.detail
                       for result in results), (
                f"ERROR: falta el control de capas para el caso {missing}. POR QUÉ: puede pasar una versión incompleta. "
                "CÓMO: revisá la evidencia en verification/checks.py.")


def test_a_layer_left_out_on_purpose_needs_its_reason_in_the_project():
    with tempfile.TemporaryDirectory() as folder:
        video = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        text = _element("text-0001", "text", "Hola", {0: (340, 400, 540, 490), 1: (342, 400, 542, 490)})
        graphic = _element("prop-0002", "graphic", "Icono", {4: (210, 700, 300, 810), 5: (210, 710, 300, 820)})
        _write_json(os.path.join(folder, "reel.layout.json"),
                    {"schema": LAYOUT_SCHEMA, "size": [1080, 1920], "fps": 25, "frame_count": 50,
                     "elements": [text, graphic], "camera_motion": False, "transition_times": []})
        _sound_record(folder, [(0.2, "pop", "interface", "subtle", -18)])
        for line, expected in (("excepcion: layers.missing", ERROR),
                               ("excepcion: layers.missing | la imagen se sostiene quieta para que se entienda", INFO)):
            with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project_file:
                project_file.write(line + "\n")
            results, _ = verify_reel(video, director_sheets=False)
            layers = [result for result in results if result.name == "Capas"]
            assert [result.status for result in layers] == [expected] and "cámara" in layers[0].detail, layers


def test_the_delivery_check_accepts_the_layer_the_project_leaves_out():
    from reel_contracts import video_digest

    def delivery_errors(folder, exception, camera_motion, effects):
        video = os.path.join(folder, "reel.mp4")
        text = _element("text-0001", "text", "Hola", {0: (340, 400, 540, 490), 1: (342, 400, 542, 490)})
        _write_json(os.path.join(folder, "reel.layout.json"),
                    {"schema": LAYOUT_SCHEMA, "size": [1080, 1920], "fps": 25, "frame_count": 50, "elements": [text],
                     "camera_motion": camera_motion, "transition_times": [], "video_sha256": video_digest(video)})
        _sound_record(folder, effects)
        with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project_file:
            project_file.write("estilo: kinetic\n" + exception)
        results, _ = verify_reel(video, director_sheets=False)
        return [result.detail for result in results if result.name == "Dirección kinética" and result.status == ERROR]

    reason = "excepcion: layers.missing | sin efectos, para que se entienda la voz\n"
    pop = [(0.2, "pop", "interface", "subtle", -18)]
    with tempfile.TemporaryDirectory() as folder:
        video = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(video, video, GOOD_REEL_WORDS, [[0.0, 0.9], [0.9, 2.0]])
        assert any("efecto audible" in detail for detail in delivery_errors(folder, "", False, []))
        assert any("transiciones" in detail for detail in delivery_errors(folder, "", False, pop))
        assert not delivery_errors(folder, reason, False, [])
        # The camera moves, so that layer was not left out: the cut still needs its transition.
        assert any("transiciones" in detail for detail in delivery_errors(folder, reason, True, pop))


def test_a_3d_piece_goes_through_the_editorial_linter_without_a_layout():
    with tempfile.TemporaryDirectory() as folder:
        video = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        names = {result.name for result in verify_reel(video, director_sheets=False)[0]}
        assert "Linter editorial" not in names, names
        with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project_file:
            project_file.write("estilo: voxel-night\n")
        results, _ = verify_reel(video, director_sheets=False)
        linted = [result for result in results if result.name == "Linter editorial"]
        assert linted and all(result.status != ERROR for result in linted), linted


def test_horizontal_hook_rechecks_the_public_render_and_keeps_issues():
    with tempfile.TemporaryDirectory() as folder:
        source = _synthetic_video(folder, "source.mp4", GOOD_REEL_SPANS, size=(640, 360))
        output = os.path.join(folder, "edited.mp4")
        words = os.path.join(folder, "source.words.json")
        _write_json(words, [dict(word=word, start=start, end=end) for word, start, end in GOOD_REEL_WORDS])
        config = os.path.join(folder, "config.json")
        _write_json(config, dict(input=source, output=output, format="horizontal", words=words))
        subprocess.run([sys.executable, os.path.expanduser("~/ekia/tools/reel.py"), config], check=True)
        path = os.path.join(folder, "edited.editorial.json")
        with open(path, encoding="utf-8") as report_file:
            report = json.load(report_file)
        command = f'{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload "{output}" --title horizontal'
        for severity, expected in (("error", EXIT_BLOCK), ("warning", EXIT_ALLOW)):
            issue = dict(code="sync", severity=severity, message="Desfase en la primera palabra")
            _write_json(path, dict(report, issues=[issue]))
            status, message = _hook(command, folder)
            assert status == expected and (status == EXIT_ALLOW or issue["message"] in message), (
                f"ERROR: {severity} sin atender ({message}). POR QUÉ: el horizontal también se revisa. "
                "CÓMO: conectá el informe al hook en verification/pre_upload_hook.py.")
        report["events"] = [event for event in report["events"] if event["layer"] != "camera"]
        _write_json(path, report)
        status, message = _hook(command, folder)
        assert status == EXIT_BLOCK and "cámara" in message, (
            f"ERROR: no se detectó la capa ausente ({message}). POR QUÉ: el informe pudo quedar viejo. "
            "CÓMO: ejecutá el control editorial del kit antes de entregar.")


def test_hook_process_blocks_with_exit_code_2_and_explains_on_stderr():
    with _home_temporary_folder() as folder:
        cut = _synthetic_video(folder, "cortado.mp4", CUT_REEL_SPANS)
        good = _synthetic_video(folder, "bien.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(good, good, GOOD_REEL_WORDS, [[0.0, 2.0]])
        upload = f'{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload "{cut}" --title v1'
        from_home = os.path.relpath(good, os.path.expanduser("~")).replace(os.sep, "/")
        good_upload_from_home = f'{KIT_PYTHON} {KIT_TOOLS}/reloop.py upload "$HOME/{from_home}" --title v1'
        without_home = {name: value for name, value in os.environ.items() if name.upper() != "HOME"}
        cases = [({"tool_name": "Bash", "cwd": folder, "tool_input": {"command": upload}}, CLAUDE_CODE_BLOCKING_EXIT, None),
                 ({"tool_name": "Bash", "cwd": folder, "tool_input": {"command": "ls"}}, 0, None),
                 ({"tool_name": "Bash", "cwd": folder, "tool_input": upload}, CLAUDE_CODE_BLOCKING_EXIT, None),  # entrada rota: falla cerrado
                 # $HOME se entiende aunque la variable no esté en el entorno: el reel bueno pasa
                 ({"tool_name": "Bash", "cwd": folder, "tool_input": {"command": good_upload_from_home}}, 0, without_home)]
        for payload, expected, environment in cases:
            result = subprocess.run([sys.executable, HOOK_SCRIPT], input=json.dumps(payload).encode("utf-8"), capture_output=True,
                                    env=environment)
            stderr = result.stderr.decode("utf-8", errors="replace")
            assert result.returncode == expected, f"esperaba {expected} y dio {result.returncode}: {stderr[-300:]}"
            assert ("bloqueada" in stderr) == (expected == CLAUDE_CODE_BLOCKING_EXIT), stderr[-300:]


def test_the_safe_area_avoids_every_instagram_zone_and_the_edge_air():
    x0, y0, x1, y1 = safe_area()
    # Medido en el iPhone de Guido (26/11/2026): 130 de aire a los costados, arriba la zona de precaución hasta 215,
    # los íconos desde x = 845 y la parte de abajo desde 1460 (con la fila «sigue esta cuenta»)
    assert (x0, y0, x1, y1) == (130, 215, 845, 1460), (x0, y0, x1, y1)
    assert (x0, y0, x1, y1) == (SIDE_MARGIN_PX, TOP_CAUTION_BOTTOM_PX, RIGHT_BUTTONS_LEFT_PX, BOTTOM_CAPTION_TOP_PX)
    assert intrusions((x0, y0, x1, y1)) == [] and cautions((x0, y0, x1, y1)) == []
    in_the_caution_zone = (300, y0 - 1, 500, y0 + 50)
    assert intrusions(in_the_caution_zone) == [] and [zone.name for zone in cautions(in_the_caution_zone)] == ["top_caution"]
    always_covered = (300, TOP_BAR_HEIGHT_PX - 1, 500, TOP_BAR_HEIGHT_PX + 50)
    assert [zone.name for zone in intrusions(always_covered)] == ["top_bar"]
    for name, box in (("right_buttons", (x1 - 10, 1200, x1 + 1, 1300)),
                      ("bottom_caption", (300, y1 - 50, 500, y1 + 1))):
        assert [zone.name for zone in intrusions(box)] == [name], (name, intrusions(box))
    for zone in ZONES:
        x_start, y_start, x_end, y_end = zone.box
        assert 0 <= x_start < x_end <= FRAME_SIZE[0] and 0 <= y_start < y_end <= FRAME_SIZE[1], zone


def test_content_may_reach_further_right_above_the_icon_column_but_never_the_edge_air():
    above_the_icons = RIGHT_BUTTONS_TOP_PX - 100
    beside_the_head = (700, above_the_icons, FRAME_SIZE[0] - SIDE_MARGIN_PX, above_the_icons + 99)
    assert intrusions(beside_the_head) == []
    stuck_to_the_edge = (700, above_the_icons, FRAME_SIZE[0] - SIDE_MARGIN_PX + 1, above_the_icons + 99)
    assert [zone.name for zone in intrusions(stuck_to_the_edge)] == [EDGE_ZONE_NAME]
    stuck_left = (SIDE_MARGIN_PX - 1, 800, 400, 900)
    assert [zone.name for zone in intrusions(stuck_left)] == [EDGE_ZONE_NAME]
    next_to_the_heart = (RIGHT_BUTTONS_LEFT_PX, RIGHT_BUTTONS_TOP_PX, 900, RIGHT_BUTTONS_TOP_PX + 50)
    assert [zone.name for zone in intrusions(next_to_the_heart)] == ["right_buttons"]
    under_the_caption = (RIGHT_BUTTONS_LEFT_PX, BOTTOM_CAPTION_TOP_PX, 900, BOTTOM_CAPTION_TOP_PX + 100)
    assert [zone.name for zone in intrusions(under_the_caption)] == ["bottom_caption"], "los íconos terminan donde empieza abajo"


def test_zones_scale_with_the_frame_size():
    half = safe_area(540, 960)
    full = safe_area()
    assert all(abs(half_value * 2 - full_value) <= 1 for half_value, full_value in zip(half, full)), (half, full)
    assert intrusions((10, 10, 20, 20), 540, 960)[0].name == "top_bar"
    assert intrusions(half, 540, 960) == []
    assert [zone.name for zone in cautions((200, 60, 300, 100), 540, 960)] == ["top_caution"]


LAYOUT_FPS = 25


def _element(identifier, kind, label, boxes, **extra):
    """Un elemento del layout: boxes = {cuadro: (x0, y0, x1, y1)} o una lista de (cuadros, caja)."""
    if not isinstance(boxes, dict):
        boxes = {frame: box for frames, box in boxes for frame in frames}
    return {"id": identifier, "kind": kind, "label": label,
            "boxes": [[frame, *box] for frame, box in sorted(boxes.items())], **extra}


def _write_layout(folder, elements, frame_count=100, name="reel", schema=LAYOUT_SCHEMA):
    path = os.path.join(folder, name + ".layout.json")
    _write_json(path, {"schema": schema, "size": [1080, 1920], "fps": LAYOUT_FPS,
                       "frame_count": frame_count, "elements": elements, "camera_motion": False, "transition_times": []})
    return os.path.join(folder, name + ".mp4")


def _layout_results(folder, elements, frame_count=100, schema=LAYOUT_SCHEMA):
    reel = _write_layout(folder, elements, frame_count, schema=schema)
    return {result.name: result for result in check_layout(reel)}


def _seconds(start, end):
    return range(round(start * LAYOUT_FPS), round(end * LAYOUT_FPS))


def test_a_reel_without_layout_says_what_was_not_checked():
    with tempfile.TemporaryDirectory() as folder:
        results = check_layout(os.path.join(folder, "reel.mp4"))
    assert [(result.name, result.status) for result in results] == [("Layout", INFO)], results
    assert "no se controlaron" in results[0].detail


def test_layout_flags_a_text_cut_at_the_edge_but_not_one_flying_in():
    flying_in = {frame: (1080 - 60 * step, 600, 1400 - 60 * step, 700) for step, frame in enumerate(_seconds(0.0, 0.16))}
    flying_in.update({frame: (700, 600, 1000, 700) for frame in _seconds(0.16, 2.0)})
    with tempfile.TemporaryDirectory() as folder:
        fine = _layout_results(folder, [_element("text-1", "text", "ENTRA", flying_in)])
        cut = _layout_results(folder, [_element("text-1", "text", "PROFESIÓN", [(_seconds(1.0, 1.5), (600, 600, 1120, 700))])])
    assert fine["Bordes"].status == OK, fine["Bordes"]
    assert cut["Bordes"].status == ERROR and "PROFESIÓN" in cut["Bordes"].detail and "40 px" in cut["Bordes"].detail, cut["Bordes"]


def test_layout_flags_overlapping_texts_but_not_well_stacked_lines():
    # Dos líneas bien apiladas del motor comparten hasta el 36 % de sus cajas de tinta sin tocarse (thresholds.py).
    stacked = [_element("text-1", "text", "tu trabajo", [(_seconds(0, 2), (200, 600, 800, 720))]),
               _element("text-2", "text", "PROFESIÓN", [(_seconds(0, 2), (200, 680, 800, 800))])]
    piled = [_element("text-1", "text", "TU", [(_seconds(0, 2), (200, 600, 800, 720))]),
             _element("text-2", "text", "TRABAJO", [(_seconds(0, 2), (200, 640, 800, 760))])]
    with tempfile.TemporaryDirectory() as folder:
        fine = _layout_results(folder, stacked)["Encimados"]
        broken = _layout_results(folder, piled)["Encimados"]
    assert fine.status == OK, fine
    assert broken.status == ERROR and "TU" in broken.detail and "TRABAJO" in broken.detail, broken


def test_layout_warns_about_instagram_zones_and_the_edge_air():
    with tempfile.TemporaryDirectory() as folder:
        inside = _layout_results(folder, [_element("text-1", "text", "HOLA", [(_seconds(0, 2), (200, 800, 800, 900))])])
        xp_bar = _layout_results(folder, [_element("xp", "graphic", "barra de XP", [(_seconds(0, 2), (300, 90, 780, 210))])])
        buttons = _layout_results(folder, [_element("text-1", "text", "CHAU", [(_seconds(0, 2), (900, 1100, 1000, 1200))])])
        caption = _layout_results(folder, [_element("text-1", "text", "SEGUIME", [(_seconds(0, 2), (200, 1450, 800, 1600))])])
        edge = _layout_results(folder, [_element("text-1", "text", "PEGADO", [(_seconds(0, 2), (20, 800, 600, 900))])])
    assert inside["Instagram"].status == OK, inside["Instagram"]
    assert xp_bar["Instagram"].status == WARNING and "barra de arriba" in xp_bar["Instagram"].detail, xp_bar["Instagram"]
    assert buttons["Instagram"].status == WARNING and "íconos" in buttons["Instagram"].detail, buttons["Instagram"]
    assert caption["Instagram"].status == WARNING and "descripción" in caption["Instagram"].detail, caption["Instagram"]
    assert edge["Instagram"].status == WARNING and "borde" in edge["Instagram"].detail, edge["Instagram"]


def test_a_scene_graphic_under_the_icons_is_a_warning_and_incomplete_layouts_are_errors():
    """Scene graphics and the camera record are mandatory to assess the finished reel."""
    target = _element("system-scene-05440-node-2", "graphic", "objeto pixel «target» de la escena «sistema»",
                      [(_seconds(0, 2), (688, 938, 952, 1162))])
    text = _element("text-1-01", "text", "HOLA", [(_seconds(0, 2), (200, 800, 800, 900))])
    with tempfile.TemporaryDirectory() as folder:
        covered = _layout_results(folder, [target, text])["Instagram"]
        current = _layout_results(folder, [text])["Instagram"]
        retired = check_layout(_write_layout(folder, [text], schema="slate.reel_layout/1"))
        for field in ("camera_motion", "transition_times"):
            incomplete = {"schema": LAYOUT_SCHEMA, "size": [1080, 1920], "fps": LAYOUT_FPS, "frame_count": 100,
                          "elements": [text], "camera_motion": False, "transition_times": []}
            incomplete.pop(field)
            _write_json(os.path.join(folder, "reel.layout.json"), incomplete)
            results = check_layout(os.path.join(folder, "reel.mp4"))
            assert any(result.status == ERROR and field in result.detail for result in results), results
    assert covered.status == WARNING and "«target»" in covered.detail and "íconos" in covered.detail, covered
    assert current.status == OK, current
    assert any(result.status == ERROR and LAYOUT_SCHEMA in result.detail for result in retired), retired


def test_layout_warns_when_a_text_covers_the_face_unless_it_goes_behind_the_person():
    face = _element("face", "face", "cara", [(_seconds(0, 2), (300, 500, 780, 1000))])
    over = _element("text-1", "text", "HOLA", [(_seconds(0.5, 1.5), (250, 800, 830, 1000))])
    behind = _element("text-1", "text", "HOLA", [(_seconds(0.5, 1.5), (250, 800, 830, 1000))], behind_person=True)
    with tempfile.TemporaryDirectory() as folder:
        covering = _layout_results(folder, [face, over])["Cara"]
        hidden = _layout_results(folder, [face, behind])["Cara"]
        without_face = _layout_results(folder, [over])["Cara"]
    assert covering.status == WARNING and "HOLA" in covering.detail, covering
    assert hidden.status == OK and without_face.status == INFO, (hidden, without_face)


def test_layout_fails_when_a_thin_front_text_crosses_the_eyes_even_if_it_covers_little_of_the_face():
    """Guido (15/12/2026): «hay una parte del texto que me tapa la cara». Two thin lines over the eyes covered 10 to
    18 % of the face box, below FACE_COVER_RATIO, and the verifier let them pass."""
    face = _element("face", "face", "cara", [(_seconds(0, 2), (300, 500, 780, 1000))])   # eyes at y 680, centered at x 540
    on_eyes = _element("text-1", "text", "HOLA", [(_seconds(0.5, 1.5), (130, 650, 850, 710))])
    brief = _element("text-1", "text", "HOLA", [(_seconds(0.5, 0.6), (130, 650, 850, 710))])
    on_the_mouth = _element("text-1", "text", "HOLA", [(_seconds(0.5, 1.5), (130, 800, 850, 860))])
    sliver = _element("text-1", "text", "HOLA", [(_seconds(0.5, 1.5), (130, 735, 850, 800))])
    behind = _element("text-1", "text", "HOLA", [(_seconds(0.5, 1.5), (130, 650, 850, 710))], behind_person=True)
    side = _element("text-1", "text", "HOLA", [(_seconds(0.5, 1.5), (130, 650, 380, 710))])
    with tempfile.TemporaryDirectory() as folder:
        crossing = _layout_results(folder, [face, on_eyes])["Cara"]
        flash = _layout_results(folder, [face, brief])["Cara"]
        mouth = _layout_results(folder, [face, on_the_mouth])["Cara"]
        grazing = _layout_results(folder, [face, sliver])["Cara"]
        hidden = _layout_results(folder, [face, behind])["Cara"]
        at_the_side = _layout_results(folder, [face, side])["Cara"]
    assert crossing.status == ERROR and "HOLA" in crossing.detail and "ojos" in crossing.detail, crossing
    assert mouth.status == OK and grazing.status == OK and hidden.status == OK, (mouth, grazing, hidden)
    assert flash.status == OK and at_the_side.status == OK, (flash, at_the_side)


def test_layout_warns_when_a_pixel_graphic_covers_the_face_in_any_frame_but_not_in_scenes_without_the_person():
    """Guido, con #4 (27/11/2026): «hay ciertos pixel art que me tapan la cara». En el gancho 3 el informe pixel tapaba
    el costado de la cara y el verificador decía «ningún texto tapa la cara»: los gráficos no se miraban. Ahora avisa un
    gráfico sobre el óvalo de la cara aunque sea en un solo cuadro (el motor puede mover un gráfico con la cara); uno en
    una esquina de la caja (afuera del óvalo) no, ni uno en los cuadros sin la persona (la escena «sistema», la
    carpeta: ahí el layout no trae la cara)."""
    face_box = (480, 530, 800, 890)                       # 320 × 360: como la cara del gancho 3 de #4
    face = _element("face", "face", "cara", [(_seconds(0, 2), face_box)])
    report = _element("pixel-prop-0007", "graphic", "objeto pixel «report»",
                      [(_seconds(0.5, 1.5), (735, 520, 905, 745))])          # el costado de la frente y la sien
    one_frame = _element("pixel-prop-0009", "graphic", "objeto pixel «bug»", {40: (560, 640, 700, 760)})
    corner = _element("pixel-prop-0008", "graphic", "objeto pixel «book»",
                      [(_seconds(0.5, 1.5), (760, 500, 930, 610))])          # la esquina de la caja: no es cara
    robot = _element("system-scene-00300-robot", "graphic", "robotito de la escena «sistema»",
                     [(_seconds(2, 3), (400, 500, 800, 900))])               # después de la cara: otra escena
    with tempfile.TemporaryDirectory() as folder:
        covering = _layout_results(folder, [face, report])["Cara"]
        for_a_frame = _layout_results(folder, [face, one_frame])["Cara"]
        in_the_corner = _layout_results(folder, [face, corner])["Cara"]
        without_person = _layout_results(folder, [face, robot])["Cara"]
    assert covering.status == WARNING and "«report»" in covering.detail and "10 %" in covering.detail, covering
    assert "gráfico" in covering.detail, covering
    assert for_a_frame.status == WARNING and "«bug»" in for_a_frame.detail and "1.60 y 1.64 s" in for_a_frame.detail, \
        for_a_frame
    assert in_the_corner.status == OK and "ni gráfico" in in_the_corner.detail, in_the_corner
    assert without_person.status == OK, without_person


def test_the_face_oval_share_counts_the_face_and_not_the_corners_of_its_box():
    from layout_checks import face_cover_share
    face = (0, 0, 200, 300)
    assert abs(face_cover_share(face, face) - 1.0) < 1e-9
    assert abs(face_cover_share((0, 0, 100, 300), face) - 0.5) < 0.01, "la mitad izquierda es la mitad del óvalo"
    assert face_cover_share((0, 0, 30, 40), face) == 0.0, "una esquina de la caja no es cara"
    assert face_cover_share((300, 0, 400, 300), face) == 0.0


def _visible(fractions_by_span):
    """«visible» del layout: [[cuadro, fracción], …] a partir de [(segundos, fracción), …]."""
    return [[frame, fraction] for frames, fraction in fractions_by_span for frame in frames]


def test_layout_warns_when_a_text_behind_the_person_is_never_readable():
    """Como la captura de Guido (v8, 26/11/2026): «IMPORTA» detrás de la cabeza se ve entre el 30 y el 71 % y nunca
    se lee; «NO», arriba, se ve casi entero."""
    box = (60, 420, 1020, 570)
    never = _element("text-32-behind-02", "text", "importa", [(_seconds(0, 4), box)], behind_person=True,
                     visible=_visible([(_seconds(0, 0.3), 0.71), (_seconds(0.3, 2.0), 0.30), (_seconds(2.0, 4.0), 0.46)]))
    no = _element("text-32-behind-01", "text", "no", [(_seconds(0, 4), (420, 290, 640, 410))], behind_person=True,
                  visible=_visible([(_seconds(0, 4), 0.99)]))
    lifted = _element("text-32-behind-02", "text", "importa", [(_seconds(0, 4), box)], behind_person=True,
                      visible=_visible([(_seconds(0, 2.0), 0.40), (_seconds(2.0, 4.0), 0.82)]))
    flicker = _element("text-32-behind-02", "text", "importa", [(_seconds(0, 4), box)], behind_person=True,
                       visible=_visible([(_seconds(0, 0.2), 0.90), (_seconds(0.2, 4.0), 0.40)]))
    unmeasured = _element("text-32-behind-02", "text", "importa", [(_seconds(0, 4), box)], behind_person=True)
    with tempfile.TemporaryDirectory() as folder:
        hidden = _layout_results(folder, [never, no])["Legible"]
        readable = _layout_results(folder, [lifted, no])["Legible"]
        too_short = _layout_results(folder, [flicker])["Legible"]
        without_data = _layout_results(folder, [unmeasured])["Legible"]
    assert hidden.status == WARNING and "importa" in hidden.detail and "71 %" in hidden.detail, hidden
    assert "«no»" not in hidden.detail, "«NO» se ve entero"
    assert readable.status == OK, readable
    assert too_short.status == WARNING, "0,2 s a la vista no alcanzan para leerla"
    assert without_data.status == INFO, without_data


def test_a_behind_text_that_is_read_on_top_in_a_scene_without_mask_is_legible():
    """El mismo «IMPORTA» va tapado detrás de la cabeza en una escena y encima en otra sin máscara (con «unmasked_of»):
    en esa segunda escena se lee entero, así que no hay aviso (la misma regla que usa el motor)."""
    box = (60, 420, 1020, 570)
    covered = _element("text-1-behind-02", "text", "importa", [(_seconds(0, 1), box)], behind_person=True,
                       visible=_visible([(_seconds(0, 1), 0.30)]))
    on_top = _element("text-1-02", "text", "importa", [(_seconds(1, 2), box)], unmasked_of="text-1-behind-02")
    short_on_top = _element("text-1-02", "text", "importa", [(_seconds(1, 1.2), box)], unmasked_of="text-1-behind-02")
    with tempfile.TemporaryDirectory() as folder:
        readable = _layout_results(folder, [covered, on_top])["Legible"]
        too_short = _layout_results(folder, [covered, short_on_top])["Legible"]
    assert readable.status == OK, readable
    assert too_short.status == WARNING, "0,2 s encima no alcanzan"


def test_the_layout_reader_takes_the_color_and_weight_of_each_text_and_rejects_an_unknown_weight():
    with tempfile.TemporaryDirectory() as folder:
        _write_layout(folder, [_element("text-1-01", "text", "NO", [(_seconds(0, 1), (300, 400, 500, 540))],
                                        accent=True, weight="heavy"),
                               _element("text-1-02", "text", "vos", [(_seconds(0, 1), (300, 600, 500, 660))])])
        words = {element.label: element for element in load_layout(os.path.join(folder, "reel.layout.json")).elements}
        _write_layout(folder, [_element("text-1-01", "text", "NO", [(_seconds(0, 1), (300, 400, 500, 540))],
                                        weight="black")], name="mal")
        try:
            load_layout(os.path.join(folder, "mal.layout.json"))
            rejected = None
        except ValueError as error:
            rejected = error
    assert (words["NO"].accent, words["NO"].weight) == (True, "heavy")
    assert (words["vos"].accent, words["vos"].weight) == (False, ""), "sin las claves: ni de color ni grosor conocido"
    assert rejected is not None and "weight" in str(rejected), rejected


def _caution_result(folder, height, accent=False, weight=None, kind="text", label="NO", letters=False,
                    top=TOP_BAR_HEIGHT_PX + 10):
    """El chequeo «Instagram» de un elemento de ese alto que arranca en y = top (por defecto, adentro de la zona de
    precaución de arriba). letters: un gráfico que son letras (el «LEVEL UP!» pixel)."""
    extra = {key: value for key, value in (("accent", accent), ("weight", weight), ("letters", letters)) if value}
    element = _element("text-1-01" if kind == "text" else "graphic-1", kind, label,
                       [(_seconds(0, 2), (300, top, 600, top + height))], **extra)
    return _layout_results(folder, [element])["Instagram"]


def test_in_the_caution_zone_letters_drawn_as_a_graphic_are_judged_as_text():
    """Guido (27/11/2026): «ciertas letras que son gruesas y grandes, no importa si van un poco por encima del borde
    superior». Un gráfico que son letras («letters», como el «LEVEL UP!» pixel) se juzga como un texto en la zona de
    precaución: grande y de color es información; chico, aviso. Sin «letters» sigue siendo un gráfico (aviso), y arriba
    de la zona de precaución (la barra de la hora) nada entra."""
    accent_height = CAUTION_ACCENT_MIN_HEIGHT_PX
    with tempfile.TemporaryDirectory() as folder:
        big = _caution_result(folder, accent_height, accent=True, weight="heavy", kind="graphic",
                              label="letras «LEVEL UP!»", letters=True)
        small = _caution_result(folder, accent_height - 1, accent=True, weight="heavy", kind="graphic",
                                label="letras «LEVEL UP!»", letters=True)
        figure = _caution_result(folder, 3 * accent_height, accent=True, weight="heavy", kind="graphic",
                                 label="objeto pixel «target»")
        above = _caution_result(folder, 3 * accent_height, accent=True, weight="heavy", kind="graphic",
                                label="letras «LEVEL UP!»", letters=True, top=TOP_BAR_HEIGHT_PX - 20)
        broken = _layout_results(folder, [_element("graphic-1", "graphic", "x", [(_seconds(0, 1), (300, 400, 600, 500))],
                                                   letters="sí")])
    assert big.status == INFO and "se distingue" in big.detail and "«letras «LEVEL UP!»»" in big.detail, big
    assert small.status == WARNING and "se confunde con los botones" in small.detail, small
    assert figure.status == WARNING and "Reels Amigos" in figure.detail, figure
    assert above.status == WARNING and "barra de arriba" in above.detail, above
    assert broken["Layout"].status == ERROR and "letters" in broken["Layout"].detail, broken


def test_in_the_caution_zone_a_text_that_stands_out_from_instagram_is_info_and_one_that_does_not_is_a_warning():
    """Guido (26/11/2026): «en general encaja cualquier palabra o cualquier frase […] siempre y cuando se distinga del
    fondo». La interfaz es texto blanco de ~40 px («+ Reels Amigos»): grande y grueso se distingue aunque sea blanco;
    de color, si no es chico. Chico o fino, sobre todo blanco, se confunde con los botones. Cerca de cada límite."""
    white, accent = CAUTION_WHITE_MIN_HEIGHT_PX, CAUTION_ACCENT_MIN_HEIGHT_PX
    with tempfile.TemporaryDirectory() as folder:
        big_white_heavy = _caution_result(folder, white, weight="heavy")
        big_white_bold = _caution_result(folder, white, weight="bold")
        almost_big_white = _caution_result(folder, white - 1, weight="heavy")
        big_white_thin = _caution_result(folder, 3 * white, weight="regular")
        unknown_weight = _caution_result(folder, 3 * white)
        colored = _caution_result(folder, accent, accent=True, weight="regular")
        small_colored = _caution_result(folder, accent - 1, accent=True, weight="heavy")
        graphic = _caution_result(folder, 3 * white, kind="graphic", label="barra de XP")
    for result in (big_white_heavy, big_white_bold, colored):
        assert result.status == INFO and "precaución" in result.detail and "«NO»" in result.detail, result
    for result in (almost_big_white, big_white_thin, unknown_weight, small_colored):
        assert result.status == WARNING and "se confunde con los botones" in result.detail, result
    assert "79 px de alto" in almost_big_white.detail and "regular" in big_white_thin.detail, almost_big_white
    assert graphic.status == WARNING and "Reels Amigos" in graphic.detail, graphic


def test_layout_warns_about_repeated_or_too_short_graphic_scenes():
    # Reglas del estilo kinético: una escena no se repite y se ve al menos un segundo (el «level up» dura más de 1 s).
    scenes = [_element("map-1", "graphic", "mapa", [(_seconds(0, 1.5), (300, 600, 780, 1000))], scene="mapa"),
              _element("map-2", "graphic", "mapa", [(_seconds(5, 6.5), (300, 600, 780, 1000))], scene="mapa"),
              _element("clock", "graphic", "cronómetro", [(_seconds(2, 2.6), (700, 400, 900, 600))], scene="reloj"),
              _element("level", "graphic", "level up", [(_seconds(3, 4.4), (300, 300, 780, 500))], scene="level up")]
    with tempfile.TemporaryDirectory() as folder:
        result = _layout_results(folder, scenes, frame_count=200)["Escenas"]
        unnamed = _layout_results(folder, [_element("x", "graphic", "x", [(_seconds(0, 1), (300, 600, 780, 1000))])])["Escenas"]
    assert result.status == WARNING, result
    assert "«mapa» se repite" in result.detail and "«reloj» se ve 0.60 s" in result.detail, result.detail
    assert "level up" not in result.detail and unnamed.status == INFO, (result.detail, unnamed)


def test_scene_check_and_motion_strip_locate_the_same_side_jump_of_a_floating_icon():
    from review_sheets import layout_moments

    icon = _element("floating-icon-0007", "graphic", "ícono «mapa»",
                    [(range(15), (744, 695, 942, 868)), (range(15, 50), (130, 695, 328, 868))], scene="mapa")
    with tempfile.TemporaryDirectory() as folder:
        result = _layout_results(folder, [icon])["Escenas"]
        moments = layout_moments(load_layout(os.path.join(folder, "reel.layout.json")))
    assert result.status == WARNING and all(part in result.detail for part in ("mapa", "614 px", "0.56", "0.60")), (
        f"ERROR: el salto de costado no se localizó en Escenas ({result}). POR QUÉ: el ícono desaparece de la mirada. "
        "CÓMO: revisá check_graphic_scenes en verification/layout_checks.py.")
    assert any(moment.frame == 15 and "614 px/cuadro" in moment.reason for moment in moments), (
        "ERROR: la tira perdió el salto. POR QUÉ: se necesita verlo junto al aviso. "
        "CÓMO: revisá layout_moments en verification/review_sheets.py.")


def test_scene_check_respects_separate_icons_appearances_and_intentional_motion():
    left, right = (130, 695, 328, 868), (744, 695, 942, 868)
    smooth = {frame: (130 + 25 * frame, 695, 328 + 25 * frame, 868) for frame in range(25)}
    graphics = [
        _element("floating-icon-0001", "graphic", "a", [(range(25), right)], scene="primero"),
        _element("floating-icon-0002", "graphic", "b", [(range(25, 50), left)], scene="segundo"),
        _element("floating-icon-0003", "graphic", "c", [(range(20), left), (range(21, 45), right)], scene="dos entradas"),
        _element("floating-icon-0004", "graphic", "d", smooth, scene="viaje"),
        _element("actor-0005", "graphic", "e", [(range(20), left), (range(20, 45), right)], scene="otra animación"),
    ]
    with tempfile.TemporaryDirectory() as folder:
        result = _layout_results(folder, graphics)["Escenas"]
    assert result.status == OK, (
        f"ERROR: se marcó un salto que no corresponde ({result}). POR QUÉ: solo importa una aparición continua del ícono. "
        "CÓMO: revisá check_graphic_scenes en verification/layout_checks.py.")


def test_a_scene_that_flashes_twice_close_together_counts_only_the_frames_it_is_seen():
    # Cuadros 0–4 y 40–44 a 25 fps: se juntan en una aparición, pero se ve 0,40 s, no los 1,8 s de punta a punta.
    flashes = [_element("clock", "graphic", "cronómetro", [(range(0, 5), (700, 400, 900, 600)),
                                                            (range(40, 45), (700, 400, 900, 600))], scene="reloj")]
    with tempfile.TemporaryDirectory() as folder:
        result = _layout_results(folder, flashes, frame_count=100)["Escenas"]
    assert result.status == WARNING and "«reloj» se ve 0.40 s" in result.detail, result


def test_layout_warns_about_big_gaps_between_words_of_a_line():
    # La v4: «usá la IA para» repartida a lo ancho. El espacio normal es ≈ 0,3 em; la caja de tinta mide ≈ 0,7 em.
    spread = [_element("w1", "text", "usá", [(_seconds(0, 1), (100, 800, 260, 880))]),
              _element("w2", "text", "la", [(_seconds(0, 1), (480, 800, 560, 880))])]
    normal = [_element("w1", "text", "usá", [(_seconds(0, 1), (100, 800, 260, 880))]),
              _element("w2", "text", "la", [(_seconds(0, 1), (290, 800, 370, 880))])]
    with tempfile.TemporaryDirectory() as folder:
        wide = _layout_results(folder, spread)["Huecos"]
        fine = _layout_results(folder, normal)["Huecos"]
    assert wide.status == WARNING and "220 px" in wide.detail and fine.status == OK, (wide, fine)


def test_word_gaps_are_measured_only_inside_one_text_block():
    # IMG_4554 v5: «contexto» y «fuente» son etiquetas de dos objetos, en dos bloques del motor (text-0040, text-0041):
    # a la misma altura y lejos, pero no son una línea repartida. Las de un mismo bloque sí se miden.
    def word(identifier, label, left):
        return _element(identifier, "text", label, [(_seconds(0, 1), (left, 800, left + 160, 880))])

    two_labels = [word("text-0040-01", "contexto", 100), word("text-0041-01", "fuente", 620)]
    one_spread_line = [word("text-0040-01", "usá", 100), word("text-0040-02", "la", 620)]
    with tempfile.TemporaryDirectory() as folder:
        labels = _layout_results(folder, two_labels)["Huecos"]
        spread = _layout_results(folder, one_spread_line)["Huecos"]
    assert labels.status == OK and spread.status == WARNING, (labels, spread)


def test_word_gaps_are_measured_only_between_neighbouring_words():
    # Cuatro palabras de 100×80 px con 30 px entre cada una: ningún hueco real pasa el límite, aunque la primera y la
    # cuarta estén a 290 px.
    line = [_element(f"w{index}", "text", f"palabra{index}",
                     [(_seconds(0, 1), (100 + 130 * index, 800, 200 + 130 * index, 880))]) for index in range(4)]
    with tempfile.TemporaryDirectory() as folder:
        result = _layout_results(folder, line)["Huecos"]
    assert result.status == OK, result


def test_a_broken_layout_is_an_error_that_says_what_is_wrong():
    with tempfile.TemporaryDirectory() as folder:
        reel = _write_layout(folder, [{"id": "t", "kind": "texto", "label": "x", "boxes": []}])
        results = check_layout(reel)
    assert [(result.name, result.status) for result in results] == [("Layout", ERROR)] and "kind" in results[0].detail


def test_the_contact_sheet_has_a_frame_per_text_change_and_marks_the_instagram_zones():
    with tempfile.TemporaryDirectory() as folder:
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)          # 2 s a 25 cuadros: 50 cuadros
        _write_layout(folder, [_element("a", "text", "UNO", [(range(0, 20), (200, 800, 800, 900))]),
                               _element("b", "text", "DOS", [(range(20, 35), (200, 800, 800, 900))]),
                               _element("c", "text", "TRES", [(range(35, 50), (200, 800, 800, 900))])], frame_count=50)
        layout = load_layout(os.path.join(folder, "reel.layout.json"))
        sheet = make_contact_sheet(reel, LAYOUT_FPS, 50, (1080, 1920), layout=layout)
        image = Image.open(sheet.pages[0]).convert("RGB")
        top_band, middle = image.getpixel((90, 8)), image.getpixel((90, 160))   # y = 48 del cuadro: la barra de siempre
        caution = image.getpixel((90, (TOP_BAR_HEIGHT_PX + TOP_CAUTION_BOTTOM_PX) // 2 // 6))   # la hoja va a 1/6
        words = [Word("hola", 0.2, 0.7), Word("qué", 0.8, 1.3), Word("tal", 1.4, 1.9)]
        by_words = make_contact_sheet(reel, LAYOUT_FPS, 50, (1080, 1920), words=words)
    assert sheet.frames == (9, 27, 42), sheet.frames
    assert image.size == (6 * 180, 320) and len(sheet.pages) == 1
    assert top_band[0] > top_band[1] + 30 and abs(middle[0] - middle[1]) < 15, (top_band, middle)   # zona de Instagram en rojo
    # la zona de precaución en amarillo: rojo y verde parejos, arriba del azul (en rojo, el verde queda abajo)
    assert abs(caution[0] - caution[1]) < 30 and caution[1] > caution[2] + 30, (caution, top_band)
    assert by_words.frames == (2, 12, 27, 42), by_words.frames


def test_the_contact_sheet_shows_every_time_an_element_appears():
    # Un gráfico que se ve en los cuadros 0–24 y otra vez en 75–99: la hoja tiene que mostrar las dos veces.
    elements = [_element("g", "graphic", "barra de XP", [(range(0, 25), (300, 600, 780, 700)),
                                                         (range(75, 100), (300, 600, 780, 700))])]
    with tempfile.TemporaryDirectory() as folder:
        _write_layout(folder, elements, frame_count=100)
        layout = load_layout(os.path.join(folder, "reel.layout.json"))
    frames = choose_frames(LAYOUT_FPS, 100, layout=layout)
    assert any(frame < 25 for frame in frames) and any(frame >= 75 for frame in frames), frames


def test_the_contact_sheet_draws_a_text_box_narrower_than_a_tile_pixel():
    # Codex en el PR 3: (600, 800, 601, 900) achicado a 180×320 quedaba con el borde derecho antes que el izquierdo y
    # Pillow cortaba toda la verificación.
    with tempfile.TemporaryDirectory() as folder:
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_layout(folder, [_element("i", "text", "i", [(range(0, 50), (600, 800, 601, 900))]),
                               _element("raya", "text", "-", [(range(0, 50), (200, 1000, 800, 1001))])], frame_count=50)
        layout = load_layout(os.path.join(folder, "reel.layout.json"))
        sheet = make_contact_sheet(reel, LAYOUT_FPS, 50, (1080, 1920), layout=layout)
        drawn = os.path.exists(sheet.pages[0])
    assert drawn and sheet.frames, sheet


def test_the_contact_sheet_marks_the_face_and_the_eye_point_the_engine_used():
    """Guido vio a ojo que el círculo de los ojos se había corrido: la hoja marca en magenta la caja de la cara y el
    punto de los ojos que usó el motor en cada cuadro, así un seguimiento perdido se ve sin abrir el video."""
    face_box, eye_point = (380, 700, 700, 1180), (540, 900)
    face = _element("face", "face", "cara", [(range(0, 50), face_box)],
                    eyes=[[frame, *eye_point] for frame in range(50)])
    with tempfile.TemporaryDirectory() as folder:
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_layout(folder, [face], frame_count=50)
        layout = load_layout(os.path.join(folder, "reel.layout.json"))
        sheet = make_contact_sheet(reel, LAYOUT_FPS, 50, (1080, 1920), layout=layout)
        image = Image.open(sheet.pages[0]).convert("RGB")
    scale = 180 / 1080                                     # la miniatura es de 180×320
    center = (round(eye_point[0] * scale), round(eye_point[1] * scale))
    marked, plain = image.getpixel(center), image.getpixel((center[0] + 12, center[1] + 12))
    box_edge = image.getpixel((round(face_box[0] * scale), round(1000 * scale)))
    assert layout.elements[0].eyes == {frame: eye_point for frame in range(50)} and sheet.marks_eyes
    for pixel in (marked, box_edge):   # magenta (con el JPEG, una raya de un píxel pierde un poco de color)
        assert pixel[0] > pixel[1] + 60 and pixel[2] > pixel[1] + 50, (pixel, "magenta")
    assert abs(plain[0] - plain[1]) < 15, (plain, "fuera de la marca queda el gris del video")


def _fast_prop_layout(folder):
    """Un reel de 2 s (50 cuadros) con un bloque de texto que entra en el cuadro 5 y un objeto pixel que cruza rápido
    (40 px por cuadro) del cuadro 20 al 30, solo en el cuadro."""
    words = [_element("text-0001-01", "text", "hola", [(range(5, 50), (200, 1200, 500, 1300))]),
             _element("text-0001-02", "text", "vos", [(range(5, 50), (540, 1200, 800, 1300))])]
    prop = _element("prop", "graphic", "objeto pixel «report»",
                    {frame: (200 + 40 * (frame - 20), 600, 330 + 40 * (frame - 20), 780) for frame in range(20, 31)})
    return _write_layout(folder, words + [prop], frame_count=50)


def test_the_director_sheets_show_the_reel_at_phone_size_and_strips_around_each_fast_moment():
    """V10: además de la hoja de cuadros, el verificador arma una hoja a tamaño celu (los mismos cuadros, a 360 px de
    ancho y sin marcas) y tiras de 10 cuadros seguidos en cada momento de movimiento rápido: el bloque de texto que
    entra, el objeto que cruza (recortado alrededor de él, con el cuadro más rápido en amarillo) y el corte del crudo."""
    from review_sheets import choose_strips, cut_moments, layout_moments, make_review_sheets
    from thresholds import (MOTION_STRIP_FRAMES, MOTION_STRIP_TILE, PHONE_SHEET_COLUMNS, PHONE_SHEET_SUFFIX,
                            PHONE_SHEET_TILE)
    with tempfile.TemporaryDirectory() as folder:
        # Encode each frame number as a different grayscale level.
        reel = os.path.join(folder, "reel.mp4")
        subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i",
                        "color=gray:s=360x640:d=2:r=25,geq=lum='16+4*N':cb=128:cr=128,scale=1080:1920",
                        "-c:v", "libx264", "-preset", "ultrafast", reel], check=True)
        _fast_prop_layout(folder)
        cuts = os.path.join(folder, "reel" + CUTS_MANIFEST_SUFFIX)
        _write_json(cuts, {"fuente": "crudo.mp4", "transcripcion_fuente": "crudo.words.json",
                           "segmentos": [[10.0, 11.6], [20.0, 20.4]]})            # un corte a los 1,6 s (cuadro 40)
        layout = load_layout(os.path.join(folder, "reel.layout.json"))
        frames = choose_frames(LAYOUT_FPS, 50, layout=layout)
        moments = layout_moments(layout) + cut_moments(cuts, LAYOUT_FPS)
        sheets = make_review_sheets(reel, LAYOUT_FPS, 50, (1080, 1920), frames, layout, cuts)
        phone = Image.open(sheets.phone_pages[0]).convert("RGB")
        motion = Image.open(sheets.motion_pages[0]).convert("RGB")
        in_review_folder = all(os.path.dirname(path) == os.path.join(folder, REVIEW_FOLDER)
                               for path in sheets.phone_pages + sheets.motion_pages)
    reasons = {(moment.frame, moment.reason.split(" ")[0]) for moment in moments}
    assert {(5, "entra"), (20, "entra"), (40, "corte")} <= reasons, reasons
    assert any(reason.startswith("se mueve") for _, reason in ((m.frame, m.reason) for m in moments)), moments
    assert sheets.phone_pages[0].endswith("reel" + PHONE_SHEET_SUFFIX) and in_review_folder
    # The closing frame adds a fifth tile on a new row.
    assert len(frames) == 4 and 49 not in frames, frames
    assert phone.size == (PHONE_SHEET_COLUMNS * PHONE_SHEET_TILE[0], 2 * PHONE_SHEET_TILE[1]), phone.size
    for index, frame in enumerate([*frames, 49]):
        row, column = divmod(index, PHONE_SHEET_COLUMNS)
        center = ((column + 0.5) * PHONE_SHEET_TILE[0], (row + 0.5) * PHONE_SHEET_TILE[1])
        expected = round(frame * 4 * 255 / 219)  # Limited-range Y to full-range RGB.
        assert abs(phone.getpixel(center)[0] - expected) <= 2, (index, frame, phone.getpixel(center))
    assert sheets.strips == 3, sheets   # el texto (cuadro 5), el objeto (20 a 30) y el corte (40)
    cropped = [strip.region is not None for strip in choose_strips(moments, 50, (1080, 1920))]
    assert cropped == [False, True, False], ("solo la tira del objeto va recortada", cropped)
    row_height = motion.height // 3
    assert motion.width == MOTION_STRIP_FRAMES * MOTION_STRIP_TILE[0] and row_height > MOTION_STRIP_TILE[1], motion.size
    border = motion.getpixel((3 * MOTION_STRIP_TILE[0] + 1, row_height + row_height // 2))   # el cuadro 20, borde izquierdo
    assert border[0] > 200 and border[1] > 170 and border[2] < 90, ("el cuadro del momento va con borde amarillo", border)


def test_a_broken_cuts_list_reports_its_error_instead_of_breaking_the_director_sheets():
    """Codex en el PR #30: con un tramo que no es un par de números, «Cortes» da su error y las hojas del director
    salen igual (sin tiras de cortes), en vez de cortar la verificación con un TypeError."""
    from review_sheets import cut_moments
    with tempfile.TemporaryDirectory() as folder:
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _fast_prop_layout(folder)
        cuts = os.path.join(folder, "reel" + CUTS_MANIFEST_SUFFIX)
        _write_json(cuts, {"fuente": "crudo.mp4", "transcripcion_fuente": "crudo.words.json",
                           "segmentos": [None, [2, 3]]})
        results, _ = verify_reel(reel)
        moments = cut_moments(cuts, LAYOUT_FPS)
    by_name = {result.name: result for result in results}
    assert moments == [] and by_name["Cortes"].status == ERROR and by_name["Director"].status == INFO, by_name


def test_the_verifier_lists_the_director_sheets_and_the_upload_hook_skips_them():
    with tempfile.TemporaryDirectory() as folder:
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _fast_prop_layout(folder)
        results, _ = verify_reel(reel)
        director = {result.name: result for result in results}["Director"]
        quick, _ = verify_reel(reel, director_sheets=False)
    assert director.status == INFO and "_phone.jpg" in director.detail and "_motion.jpg" in director.detail, director
    assert "Director" not in {result.name for result in quick}


def test_a_layout_with_a_broken_eye_point_is_an_error_that_says_what_is_wrong():
    face = _element("face", "face", "cara", [(range(0, 5), (380, 700, 700, 1180))], eyes=[[0, 540.5, 900]])
    with tempfile.TemporaryDirectory() as folder:
        results = check_layout(_write_layout(folder, [face], frame_count=5))
    assert [(result.name, result.status) for result in results] == [("Layout", ERROR)]
    assert "eyes" in results[0].detail and "[cuadro, x, y]" in results[0].detail, results[0].detail


def test_the_sibilant_is_measured_right_next_to_the_cut_on_both_sides():
    # La calibración (audit/benchmarks/verifier_margins.py) usa la misma ventana que el detector.
    assert sibilant_probe_window(10.0, 10.0) == (10.0 - CUT_SIBILANT_PROBE_SECONDS, 10.0)       # salida
    assert sibilant_probe_window(10.0, 10.04) == (10.0, 10.0 + CUT_SIBILANT_PROBE_SECONDS)      # entrada


def test_plain_report_has_no_color_codes():
    buffer = io.StringIO()
    reporter = Reporter(buffer)
    reporter.step("Formato y peso")
    reporter.results([type("Result", (), {"name": "Final", "status": ERROR, "detail": "palabra cortada"})()])
    reporter.summary([type("Result", (), {"name": "Final", "status": ERROR, "detail": ""})()])
    output = buffer.getvalue()
    assert "\033[" not in output and "palabra cortada" in output and "[1/5]" in output


OMIT = object()


def _script(closing=None, request={"tipo": "pregunta"}, intention="educar", script_format="lista"):
    """A test script. request, intention and script_format come valid (the request is a question); OMIT drops them from the JSON."""
    script = {"titulo": "Prueba", "segundos": 30, "gancho": "Durante un tiempo cometí un error con la IA.",
              "lineas": ["Yo antes pensaba que era mala.", "Hasta que entendí cómo prepararla."]}
    if closing is not None:
        script["cierre"] = closing
    for key, value in (("intencion", intention), ("forma", script_format),
                       ("pedido", request)):
        if value is not OMIT:
            script[key] = value
    return script


def _run_script_hook(folder, command, script=None, tool_name="Bash"):
    if script is not None:
        os.makedirs(os.path.join(folder, ".kit"), exist_ok=True)
        with open(os.path.join(folder, ".kit", "guion.json"), "w", encoding="utf-8") as script_file:
            json.dump(script, script_file, ensure_ascii=False)
    payload = {"tool_name": tool_name, "cwd": folder, "tool_input": {"command": command}}
    result = subprocess.run([sys.executable, SCRIPT_HOOK], input=json.dumps(payload).encode("utf-8"), capture_output=True)
    return result.returncode, result.stderr.decode("utf-8", errors="replace")


def test_an_open_closing_question_passes_and_a_missing_one_is_an_error():
    assert review_closing("¿Y vos, cuál de estas cinco partes te falta? Contame en los comentarios.") == []
    assert [status for status, _ in review_closing("")] == [ERROR]
    assert [status for status, _ in review_closing("<em> </em>")] == [ERROR]
    no_question = review_closing("Contame en los comentarios qué te pasó a vos con la IA.")
    assert [status for status, _ in no_question] == [ERROR] and "?" in no_question[0][1]


def test_a_short_open_closing_question_needs_no_padding():
    assert review_closing("¿Qué harías vos?") == []


def test_an_open_closing_question_can_include_the_context_needed_to_answer():
    closing = ("Si tuvieras que elegir una de las dos fotos para mostrar la textura del asa sin cambiar el fondo, "
               "¿con cuál te quedarías y <em>por qué</em>?")
    assert review_closing(closing) == []


def test_only_a_yes_or_no_closing_question_without_an_invitation_warns():
    yes_or_no = review_closing("¿Alguna vez te pasó esto mismo con la inteligencia artificial?")
    assert [status for status, _ in yes_or_no] == [WARNING] and "sí o no" in yes_or_no[0][1]
    assert review_closing("¿Alguna vez te pasó esto mismo? Contame en los comentarios.") == []
    # «que» sin tilde no hace abierta la pregunta: «¿Te pasó lo que conté en este video, con tu IA?» es de sí o no
    assert [status for status, _ in review_closing("¿Te pasó lo que conté en este video, con tu IA?")] == [WARNING]


def test_the_closing_question_of_a_script_must_be_text():
    assert closing_of_script(_script("¿Qué te pasó a vos? Contame.")) == "¿Qué te pasó a vos? Contame."
    assert closing_of_script(_script()) == ""
    try:
        closing_of_script(_script(["¿Qué?"]))
    except ValueError as error:
        assert "cierre" in str(error)
    else:
        raise AssertionError("una pregunta final que no es texto tendría que dar error")


def test_the_closing_question_of_a_script_can_come_with_its_shots():
    with_shots = {"texto": "¿Cuál te falta? Contame.", "tomas": [{"plano": "medio"}]}
    assert closing_of_script(_script(with_shots)) == "¿Cuál te falta? Contame."
    assert closing_of_script(_script({"tomas": [{"plano": "medio"}]})) == ""
    try:
        closing_of_script(_script({"texto": ["¿Qué?"], "tomas": []}))
    except ValueError as error:
        assert "cierre.texto" in str(error) and "list" in str(error), error
    else:
        raise AssertionError("un cierre con un texto que no es texto tendría que dar error")


def test_the_script_hook_accepts_a_closing_question_with_its_shots():
    save = f'{KIT_PYTHON} {KIT_TOOLS}/preproduction.py save ".kit/guion.json"'
    shots = [{"plano": "medio"}]
    with tempfile.TemporaryDirectory() as folder:
        code, message = _run_script_hook(folder, save, _script({"texto": "¿Cuál te falta? Contame.", "tomas": shots}))
        assert code == 0 and message == "", message
        code, message = _run_script_hook(folder, save, _script({"texto": "Contame en los comentarios.", "tomas": shots}))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "no es una pregunta" in message, message
        code, message = _run_script_hook(folder, save, _script({"tomas": shots}))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "falta la pregunta final" in message, message
        code, message = _run_script_hook(folder, save, _script({"texto": 42, "tomas": shots}))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "cierre.texto" in message and "int" in message, message


def test_the_verifier_does_not_ask_a_reel_to_end_with_a_question():
    with tempfile.TemporaryDirectory() as folder:
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(reel, reel, GOOD_REEL_WORDS, [[0.0, 2.0]])
        results = verify_reel(reel, director_sheets=False)[0]          # «hola chau» is not a question
        blamed = [result for result in results if "pregunta" in f"{result.name} {result.detail}".lower()]
        assert not blamed, f"un reel puede cerrar sin pregunta, y el verificador la pide: {blamed}"



def _sound_record(folder, effects, light_leaks=(), name="reel.mp4", music=None):
    """Write a mix report bound to the media fixture, with an empty file for sound-only checks. music, if
    given, is a list of (file, start, end, level_db, above_voice_db, pause_above_voice_db)."""
    from reel_contracts import (SOUND_EFFECTS_KEY, SOUND_LIGHT_LEAKS_KEY, SOUND_MUSIC_KEY, SOUND_SCHEMA, SOUND_SUFFIX,
                                SOUND_VOICE_REFERENCE_KEY, SOUND_SPEECH_OVERLAPS_KEY, VIDEO_DIGEST, companion_path, video_digest)
    reel = os.path.join(folder, name)
    if not os.path.exists(reel):
        open(reel, "xb").close()
    record = {"schema": SOUND_SCHEMA, VIDEO_DIGEST: video_digest(reel), SOUND_SPEECH_OVERLAPS_KEY: [],
              SOUND_VOICE_REFERENCE_KEY: -39.0, SOUND_LIGHT_LEAKS_KEY: list(light_leaks),
              SOUND_EFFECTS_KEY: [{"time": time, "kind": kind, "family": family, "level": level,
                                   "above_voice_db": above} for time, kind, family, level, above in effects]}
    if music is not None:
        record[SOUND_MUSIC_KEY] = [{"file": file, "start": start, "end": end, "level_db": level,
                                    "above_voice_db": above, "pause_above_voice_db": pauses}
                                   for file, start, end, level, above, pauses in music]
    _write_json(companion_path(reel, SOUND_SUFFIX), record)
    return reel


def _sound_checks(reel):
    from sound_checks import check_sound
    return {result.name: result for result in check_sound(reel)}


def test_audio_report_from_another_export_or_without_the_bus_measurement_is_rejected():
    from reel_contracts import SOUND_SUFFIX, SOUND_SPEECH_OVERLAPS_KEY, companion_path
    from sound_checks import SOUND_CHECK_NAME, load_sound_record
    with tempfile.TemporaryDirectory() as folder:
        first = _synthetic_video(folder, "first.mp4", GOOD_REEL_SPANS)
        second = _synthetic_video(folder, "second.mp4", [(0.2, 0.7)])
        _sound_record(folder, [(0.4, "click", "interface", "medium", -6)], name="first.mp4")
        report, _ = load_sound_record(first)
        incomplete = dict(report)
        incomplete.pop(SOUND_SPEECH_OVERLAPS_KEY, None)
        for target, data, expected in [(second, report, "MP4"), (first, incomplete, SOUND_SPEECH_OVERLAPS_KEY)]:
            _write_json(companion_path(target, SOUND_SUFFIX), data)
            issue = _sound_checks(target)[SOUND_CHECK_NAME]
            assert issue.status == ERROR and expected in issue.detail
            try:
                load_sound_record(target)
            except ValueError as error:
                assert expected in str(error), error
            else:
                raise AssertionError(f"Se aceptó un informe ajeno o incompleto para {target}")


def test_local_speech_overlap_rejects_broken_measurements():
    """Invalid peaks must reach the editor as a mix record error, before cutting or reporting them."""
    from reel_contracts import (SOUND_EFFECT_TIME_KEY, SOUND_OVERLAP_DB_KEY, SOUND_SPEECH_OVERLAPS_KEY,
                                SOUND_SUFFIX, companion_path)
    from sound_checks import load_sound_record
    with tempfile.TemporaryDirectory() as folder:
        reel = _sound_record(folder, [])
        record, path = load_sound_record(reel)
        assert path == companion_path(reel, SOUND_SUFFIX)
        peak = {SOUND_EFFECT_TIME_KEY: .025, SOUND_OVERLAP_DB_KEY: -1.1, "start": 0, "end": .06, "window_db": [-1.1, -2]}
        for invalid in (None, {}, [None], [{}], [{**peak, "window_db": []}], [{**peak, "window_db": [-1.1]}],
                        [{**peak, "window_db": [True, -1.1]}], [{**peak, "window_db": [-2, -2]}], [{**peak, SOUND_EFFECT_TIME_KEY: -0.1}],
                        [{**peak, SOUND_EFFECT_TIME_KEY: True}], [{**peak, SOUND_EFFECT_TIME_KEY: float("nan")}],
                        [{**peak, SOUND_OVERLAP_DB_KEY: 10 ** 500}], [{**peak, "start": .04}], [{**peak, "end": .01}],
                        [{SOUND_EFFECT_TIME_KEY: .02, SOUND_OVERLAP_DB_KEY: -1.1}],
                        [{**peak, SOUND_OVERLAP_DB_KEY: "4"}], [{**peak, SOUND_OVERLAP_DB_KEY: float("inf")}]):
            with open(path, "w", encoding="utf-8") as target:
                json.dump({**record, SOUND_SPEECH_OVERLAPS_KEY: invalid}, target)
            try:
                load_sound_record(reel)
            except ValueError as error:
                assert SOUND_SPEECH_OVERLAPS_KEY in str(error) and os.path.basename(path) in str(error)
            else:
                raise AssertionError(invalid)
        with open(path, "w", encoding="utf-8") as target:
            json.dump({**record, SOUND_SPEECH_OVERLAPS_KEY: [peak]}, target)
        assert load_sound_record(reel)[0][SOUND_SPEECH_OVERLAPS_KEY] == [peak]


def test_a_non_kinetic_reel_can_have_no_sound_record():
    with tempfile.TemporaryDirectory() as folder:
        results = _sound_checks(os.path.join(folder, "reel_v1.mp4"))
        assert [result.status for result in results.values()] == [INFO], results
        assert "reel_v1.sound.json" in next(iter(results.values())).detail


def test_light_leaks_are_an_error_in_a_new_reel():
    """Guido (30/11/2026): «Quiero sacar el efecto visual de transición»: un reel nuevo con destellos no se sube."""
    with tempfile.TemporaryDirectory() as folder:
        reel = _sound_record(folder, [], light_leaks=[3.2, 9.0])
        result = _sound_checks(reel)["Destellos"]
        assert result.status == ERROR, result
        for part in ("ERROR:", "POR QUÉ:", "CÓMO:", "light_leaks", "3.2"):
            assert part in result.detail, (part, result.detail)
        assert _sound_checks(_sound_record(folder, [], name="limpio.mp4"))["Destellos"].status == OK


def test_interface_effects_have_to_stay_under_the_voice():
    """Los de interfaz (pop, tick, click…) van por debajo de la voz: los pop de la v2 de «La cocina» sonaban 9 dB por
    encima. Since 03/12/2026 they go up to -12 (subtle) and -6 dB (medium): both pass; one at -4 dB does not."""
    from thresholds import INTERFACE_MAX_ABOVE_VOICE_DB
    with tempfile.TemporaryDirectory() as folder:
        loud = _sound_record(folder, [(2.0, "pop", "interface", "subtle", 8.9), (9.0, "impact", "accent", "strong", 0.0),
                                      (12.0, "tick", "interface", "medium", INTERFACE_MAX_ABOVE_VOICE_DB + 1)])
        result = _sound_checks(loud)["Efectos de interfaz"]
        assert result.status == ERROR and "pop" in result.detail and "2.0" in result.detail, result
        assert "2 efectos" in result.detail and "tick en 12.0" in result.detail, result.detail
        assert "ERROR:" in result.detail and "POR QUÉ:" in result.detail and "CÓMO:" in result.detail
        quiet = _sound_record(folder, [(2.0, "pop", "interface", "subtle", -12.0),
                                       (4.0, "tick", "interface", "medium", -6.0)], name="sutil.mp4")
        assert _sound_checks(quiet)["Efectos de interfaz"].status == OK


def test_booms_are_many_if_they_want_but_never_above_the_voice_nor_stepping_on_each_other():
    """Guido, 03/12/2026, «Muchos, sin tapar la voz»: a "boom" (impact, whoosh) can go on every cut and every strong
    word, with no cap on how many, but never louder than the voice (a strong one is 0 dB) and two of them never closer
    than BOOM_MIN_GAP_SECONDS (they step on each other)."""
    from thresholds import BOOM_MIN_GAP_SECONDS, EFFECT_MAX_ABOVE_VOICE_DB
    with tempfile.TemporaryDirectory() as folder:
        many = _sound_record(folder, [(0.5 + index * 1.5, "impact" if index % 2 else "whoosh", "accent", "medium", -6.0)
                                      for index in range(30)] + [(46.0, "impact", "accent", "strong", 0.0)],
                             name="muchos.mp4")
        result = _sound_checks(many)["Booms"]
        assert result.status == OK and result.detail.startswith("31"), result
        loud = _sound_record(folder, [(5.0, "impact", "accent", "strong", EFFECT_MAX_ABOVE_VOICE_DB + 2.5)],
                             name="fuerte.mp4")
        result = _sound_checks(loud)["Booms"]
        assert result.status == ERROR and "más fuerte que la voz" in result.detail and "impact en 5.0" in result.detail
        assert "ERROR:" in result.detail and "POR QUÉ:" in result.detail and "CÓMO:" in result.detail
        stepping = _sound_record(folder, [(5.0, "impact", "accent", "strong", 0.0),
                                          (5.0 + BOOM_MIN_GAP_SECONDS / 2, "whoosh", "accent", "medium", -6.0)],
                                 name="pisados.mp4")
        result = _sound_checks(stepping)["Booms"]
        assert result.status == ERROR and "se pisan" in result.detail and "5.00 y 5.25 s" in result.detail, result


def test_background_music_has_to_stay_well_under_the_voice():
    """Guido, 03/12/2026: background music, very low, so the voice is always understood. While you talk it stays
    MUSIC_MAX_ABOVE_VOICE_DB under the voice and in the pauses MUSIC_MAX_PAUSE_ABOVE_VOICE_DB; a reel without music
    says so; the music is counted in the result the verifier shows."""
    from thresholds import MUSIC_MAX_ABOVE_VOICE_DB, MUSIC_MAX_PAUSE_ABOVE_VOICE_DB
    with tempfile.TemporaryDirectory() as folder:
        low = _sound_record(folder, [], music=[("tema.mp3", 0.0, 30.0, -20.0, -20.0, -15.0)], name="bajita.mp4")
        result = _sound_checks(low)["Música"]
        assert result.status == OK and "«tema.mp3»" in result.detail and "-20.0 dB" in result.detail, result
        loud = _sound_record(folder, [], music=[("tema.mp3", 0.0, 30.0, -20.0, MUSIC_MAX_ABOVE_VOICE_DB + 3, -15.0)],
                             name="alta.mp4")
        result = _sound_checks(loud)["Música"]
        assert result.status == ERROR and "mientras hablás" in result.detail, result
        assert "ERROR:" in result.detail and "POR QUÉ:" in result.detail and "CÓMO:" in result.detail
        assert "music_level_db" in result.detail
        pauses = _sound_record(folder, [], music=[("tema.mp3", 0.0, 30.0, -20.0, -20.0,
                                                   MUSIC_MAX_PAUSE_ABOVE_VOICE_DB + 2)], name="pausas.mp4")
        result = _sound_checks(pauses)["Música"]
        assert result.status == ERROR and "en las pausas" in result.detail, result
        without_pauses = _sound_record(folder, [], music=[("tema.mp3", 0.0, 30.0, -20.0, -20.0, None)],
                                       name="sin_pausas.mp4")
        assert _sound_checks(without_pauses)["Música"].status == OK
        silent = _sound_record(folder, [], name="sin_musica.mp4")
        result = _sound_checks(silent)["Música"]
        assert result.status == INFO and "sin música" in result.detail, result


def test_the_sound_checks_run_inside_the_verifier():
    with tempfile.TemporaryDirectory() as folder:
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(reel, reel, GOOD_REEL_WORDS, [[0.0, 2.0]])
        _sound_record(folder, [], light_leaks=[0.5], music=[("tema.mp3", 0.0, 2.0, -20.0, -12.0, None)])
        statuses = {result.name: result.status for result in verify_reel(reel, director_sheets=False)[0]}
        assert statuses["Destellos"] == ERROR and statuses["Música"] == ERROR, statuses


def test_the_step_counter_matches_the_steps_the_verifier_runs():
    """Al sumar un chequeo con su paso (los destellos y efectos de sonido, 30/11/2026) la salida mostraba «[8/7]»:
    el total que muestra el comando tiene que ser el de los pasos que corre verify_reel."""
    from verify_reel import VERIFICATION_STEPS
    with tempfile.TemporaryDirectory() as folder:
        reel = _synthetic_video(folder, "reel.mp4", GOOD_REEL_SPANS)
        _write_cuts_list(reel, reel, GOOD_REEL_WORDS, [[0.0, 2.0]])
        steps = []
        verify_reel(reel, on_step=steps.append)
        assert len(steps) == VERIFICATION_STEPS, (
            f"ERROR: verify_reel corre {len(steps)} pasos y VERIFICATION_STEPS dice {VERIFICATION_STEPS}. POR QUÉ: la "
            f"salida muestra un avance imposible ([8/7]). CÓMO: actualizá VERIFICATION_STEPS en "
            f"verification/verify_reel.py. Pasos: {steps}")

def test_the_script_hook_finds_saves_through_variables_and_folders():
    with tempfile.TemporaryDirectory() as folder:
        os.makedirs(os.path.join(folder, ".kit"))
        script_path = os.path.join(folder, ".kit", "guion.json")
        with open(script_path, "w", encoding="utf-8") as script_file:
            json.dump(_script("¿Qué te pasó?"), script_file)
        command = f'PY={KIT_PYTHON}; H={KIT_TOOLS}; $PY $H/preproduction.py save ".kit/guion.json" --id 20261128-141708 --open'
        assert [save.path for save in find_saves(command, folder)] == [os.path.normpath(script_path)]
        moved = f'cd "{os.path.dirname(folder)}" && {KIT_PYTHON} {KIT_TOOLS}/preproduction.py save "{os.path.basename(folder)}/.kit/guion.json"'
        assert [save.path for save in find_saves(moved, os.path.expanduser("~"))] == [os.path.normpath(script_path)]
        assert find_saves(f'grep save {KIT_TOOLS}/preproduction.py', folder) == []
        assert find_saves(f"{KIT_PYTHON} {KIT_TOOLS}/preproduction.py show 20261128-141708", folder) == []
        assert find_saves(f"{KIT_PYTHON} -m preproduction save .kit/guion.json", folder)[0].path == os.path.normpath(script_path)


def test_the_script_hook_blocks_a_script_without_its_closing_question():
    save = f'{KIT_PYTHON} {KIT_TOOLS}/preproduction.py save ".kit/guion.json"'
    with tempfile.TemporaryDirectory() as folder:
        code, message = _run_script_hook(folder, save, _script("¿Y a vos qué te pasó? Contame en los comentarios."))
        assert code == 0 and message == "", message
        code, message = _run_script_hook(folder, save, _script("¿Te pasó alguna vez?"))    # de sí o no: avisa al guardar, no frena
        assert code == 0, message
        code, message = _run_script_hook(folder, save, _script())
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "falta la pregunta final" in message and "cierre" in message, message
        code, message = _run_script_hook(folder, save, _script("Contame en los comentarios."))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "no es una pregunta" in message, message
        powershell = f'& "$HOME\\ekia\\python\\Scripts\\python.exe" "{POWERSHELL_TOOLS}\\preproduction.py" save ".kit\\guion.json"'
        code, message = _run_script_hook(folder, powershell, _script(), tool_name="PowerShell")
        assert code == CLAUDE_CODE_BLOCKING_EXIT, message
        code, message = _run_script_hook(folder, "ls -la", None)
        assert code == 0 and message == ""


def _short_text_script(**changes):
    """A short text reel: nothing is spoken, so the request goes in the text of the post."""
    return {**_script(script_format="texto_corto"), **changes}


def test_a_short_text_reel_can_make_its_request_in_the_post():
    with tempfile.TemporaryDirectory() as folder:
        save = f"{KIT_PYTHON} {KIT_TOOLS}/preproduction.py save .kit/guion.json"
        post = "Lo que cambia es el orden.\n\n¿Qué tarea te lleva más tiempo? Contame en los comentarios."
        code, message = _run_script_hook(folder, save, _short_text_script(descripcion=post))
        assert code == 0, message
        code, message = _run_script_hook(folder, save, _short_text_script())
        assert code == 2 and "descripcion" in message, message
        spoken = {**_script(), "descripcion": post}
        assert _run_script_hook(folder, save, spoken)[0] == 2, "un guion hablado dice su pedido: la descripción no alcanza"


def test_the_script_hook_fails_closed_when_it_cannot_read_the_script():
    with tempfile.TemporaryDirectory() as folder:
        code, message = _run_script_hook(folder, f'{KIT_PYTHON} {KIT_TOOLS}/preproduction.py save "no_existe.json"')
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "no encontré el guion" in message, message
        with open(os.path.join(folder, "roto.json"), "w", encoding="utf-8") as broken:
            broken.write("{ esto no es JSON")
        code, message = _run_script_hook(folder, f'{KIT_PYTHON} {KIT_TOOLS}/preproduction.py save roto.json')
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "No pude leer el guion" in message, message


SAVE_COMMAND = f'{KIT_PYTHON} {KIT_TOOLS}/preproduction.py save ".kit/guion.json"'
ORDER_TYPES = ("pregunta", "guardar", "compartir", "comenta", "mensaje", "seguime", "enlace", "ninguno")


def test_a_script_can_combine_complete_openings_one_shared_idea_and_a_short_question():
    script = _script("¿Cuál elegirías?", script_format="comparacion")
    script["gancho"] = {"dice": "Fijate en la sombra del asa.", "placa": "La sombra"}
    script["ganchos_extra"] = [
        {"dice": "La taza sigue en el mismo lugar. No toqué ningún ajuste del celu. ¿Por qué cambia tanto la foto?"},
        {"dice": "¿Le subirías el brillo? Probá primero con un paso al costado."},
    ]
    script["lineas"] = ["Sacá una foto con la ventana de frente y otra con la luz a tu izquierda sin mover la taza."]
    with tempfile.TemporaryDirectory() as folder:
        code, message = _run_script_hook(folder, SAVE_COMMAND, script)
        assert code == 0 and message == "", message
        script["cierre"] = "Elegí una foto."
        code, message = _run_script_hook(folder, SAVE_COMMAND, script)
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "no es una pregunta" in message, message


def test_the_script_hook_needs_the_intention_the_format_and_the_request_type():
    with tempfile.TemporaryDirectory() as folder:
        question = "¿Qué te pasó a vos? Contame."
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(question))
        assert code == 0 and message == "", message
        for field, script in (("intencion", _script(question, intention=OMIT)), ("forma", _script(question, script_format=OMIT)),
                              ("pedido", _script(question, request=OMIT))):
            code, message = _run_script_hook(folder, SAVE_COMMAND, script)
            assert code == CLAUDE_CODE_BLOCKING_EXIT and f"falta «{field}»" in message, message
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(question, request={"palabra": "PRECIO"}))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "falta «pedido.tipo»" in message, message
        # a value off the list: the message says which ones go
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(question, intention="alcance"))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "«alcance»" in message and "educar" in message and "vender" in message, message
        for added in ("diario", "error_propio", "tip", "que_hago", "texto_corto"):
            code, message = _run_script_hook(folder, SAVE_COMMAND, _script(question, script_format=added))
            assert code == 0 and message == "", f"{added}: {message}"
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(question, script_format="storytelling"))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "«storytelling»" in message and "antes_despues" in message, message
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(question, request={"tipo": "suscribite"}))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "«suscribite»" in message and "comenta" in message, message
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(question, request="pregunta"))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "pedido" in message and "objeto" in message, message


def test_a_sales_script_can_close_with_a_direct_request_instead_of_a_question():
    # the case behind the change: a sales script that closes with «Escribime PRECIO» is not a question
    closing = "Escribime PRECIO y te paso la comparación."
    with tempfile.TemporaryDirectory() as folder:
        sale = {"tipo": "comenta", "palabra": "PRECIO", "que": "la comparación de precios"}
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(closing, request=sale, intention="vender"))
        assert code == 0 and message == "", message
        # the same closing with the «pregunta» request still blocks: it is not a question
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(closing, intention="vender"))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "no es una pregunta" in message, message


def test_the_closing_depends_on_the_request_type():
    spoken = {"guardar": "Guardalo para tenerlo a mano cuando armes tu primer prompt.",
              "compartir": "Mandáselo a quien siga pegándole a la IA sin prepararla.",
              "seguime": "Seguime y mañana te muestro la parte dos.",
              "enlace": "Entrá al link de la bio y bajate la plantilla."}
    with tempfile.TemporaryDirectory() as folder:
        for kind, closing in spoken.items():
            code, message = _run_script_hook(folder, SAVE_COMMAND, _script(closing, request={"tipo": kind}))
            assert code == 0 and message == "", f"{kind}: {message}"
            code, message = _run_script_hook(folder, SAVE_COMMAND, _script(request={"tipo": kind}))
            assert code == CLAUDE_CODE_BLOCKING_EXIT and "falta el cierre" in message and kind in message, f"{kind}: {message}"
        # with no request the closing is optional and a question is never required
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(request={"tipo": "ninguno"}))
        assert code == 0 and message == "", message
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script("Y así se cocina un huevo.", request={"tipo": "ninguno"}))
        assert code == 0 and message == "", message
        # a closing that is not text is still an error, with or without a request
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(42, request={"tipo": "ninguno"}))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "cierre" in message, message


def test_a_keyword_request_needs_its_word_and_what_it_gives():
    sale = {"tipo": "comenta", "palabra": "PRECIO", "que": "la comparación de precios"}
    closing = "Comentá PRECIO y te paso la comparación."
    with tempfile.TemporaryDirectory() as folder:
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(closing, request=sale))
        assert code == 0 and message == "", message
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script("comentá precio y te paso la comparación.", request=sale))
        assert code == 0 and message == "", message    # the keyword is compared ignoring case
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(closing, request={"tipo": "comenta", "que": "x"}))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "pedido.palabra" in message, message
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script(closing, request={"tipo": "comenta", "palabra": "PRECIO"}))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "pedido.que" in message, message
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script("Comentá y te paso algo.", request=sale))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "«PRECIO»" in message and "cierre" in message, message
        # mensaje: the keyword is optional, but when present the closing says it
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script("Escribime por privado y lo vemos.", request={"tipo": "mensaje"}))
        assert code == 0 and message == "", message
        code, message = _run_script_hook(folder, SAVE_COMMAND, _script("Escribime por privado.", request={"tipo": "mensaje", "palabra": "AUDITORIA"}))
        assert code == CLAUDE_CODE_BLOCKING_EXIT and "«AUDITORIA»" in message, message


def test_the_request_types_are_the_ones_of_the_contract():
    assert tuple(REQUEST_TYPES) == ORDER_TYPES
    assert tuple(INTENTIONS) == ("educar", "inspirar", "entretener", "vender")
    assert len(FORMATS) == 23 and "storytelling" not in FORMATS
    for added in ("diario", "error_propio", "dia_en_mi_vida", "aprendizajes", "expectativa_realidad", "haria_diferente",
                  "tip", "que_hago", "texto_corto"):
        assert added in FORMATS, added


def run_all():
    tests =[(name, function) for name, function in sorted(globals().items()) if name.startswith("test_") and callable(function)]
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
