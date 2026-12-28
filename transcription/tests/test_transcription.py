"""Pruebas de la transcripción precisa.

Correr con el Python del kit (no necesita pytest):  python transcription/tests/test_transcription.py
"""
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import traceback
from dataclasses import replace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import repo_paths  # noqa: E402,F401
from cli_common import use_utf8_output  # noqa: E402
from glossary import append_rule, apply_glossary, glossary_paths, load_glossaries, parse_glossary  # noqa: E402
from word_timing import (Piece, TranscribedWord, VoiceTiming, assemble_words, close_short_gaps,  # noqa: E402
                      refine_with_voice, to_json_items)
from audio_chunks import split_into_chunks  # noqa: E402

use_utf8_output()

PROGRAM = os.path.join(repo_paths.TRANSCRIPTION_FOLDER, "transcribe.py")
GLOSSARY_PROGRAM = os.path.join(repo_paths.TRANSCRIPTION_FOLDER, "add_glossary_rule.py")
WINDOW = 0.01
TIMING = VoiceTiming(window_seconds=WINDOW, max_end_extension=0.5, max_onset_delay=0.45, min_onset_run=0.03,
                     onset_lead=0.05, min_word=0.08)
EARLY_TIMING = replace(TIMING, max_early_shift=0.8, max_early_words=3)
TOLERANCE = 0.011


def _voiced(total_seconds, voice_ranges):
    voiced = [False] * int(round(total_seconds / WINDOW))
    for start, end in voice_ranges:
        for index in range(int(round(start / WINDOW)), int(round(end / WINDOW))):
            voiced[index] = True
    return voiced


def _word(text, start, model_end, last_piece_start=None, confidence=1.0):
    return TranscribedWord(text, start, model_end, confidence,
                           last_piece_start if last_piece_start is not None else start, model_end)


def _near(value, expected):
    return abs(value - expected) <= TOLERANCE


def _run(*arguments, environment=None):
    env = dict(os.environ, **(environment or {}))
    env.pop("PYTHONIOENCODING", None)   # como lo corre Claude: salida por un pipe, sin forzar la codificación
    return subprocess.run([sys.executable, *arguments], capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, env=env)


# ── Tramos ──────────────────────────────────────────────────────────────────────

def test_chunks_are_cut_in_the_middle_of_real_silences_and_cover_all_the_audio():
    silences = [(5.0, 5.3), (9.0, 9.6), (15.0, 15.25), (21.0, 21.4), (27.0, 27.3)]
    voice, cursor = [], 0.0
    for start, end in silences:
        voice.append((cursor, start))
        cursor = end
    voice.append((cursor, 30.0))
    voice.append((11.9, 11.95))   # un hueco de 50 ms adentro de la voz no es un silencio
    voiced = _voiced(30.0, voice)
    voiced[1190:1195] = [False] * 5
    chunks = split_into_chunks(voiced, [0.0] * len(voiced), WINDOW, 30.0, 4.0, 12.0, 0.2)
    assert chunks[0].start == 0 and chunks[-1].end == 30.0
    for previous, following in zip(chunks, chunks[1:]):
        assert previous.end == following.start
    for chunk in chunks:
        assert chunk.end - chunk.start <= 12.0 + TOLERANCE and not chunk.forced
    for chunk in chunks[:-1]:
        assert any(start < chunk.end < end for start, end in silences), f"corte en {chunk.end} fuera de un silencio"


def test_audio_without_any_silence_is_cut_at_the_quietest_moment_and_flagged():
    voiced = [True] * 3000
    energy = [-20.0] * 3000
    energy[950] = -60.0
    chunks = split_into_chunks(voiced, energy, WINDOW, 30.0, 4.0, 12.0, 0.2)
    assert _near(chunks[0].end, 9.5) and chunks[0].forced
    assert all(chunk.end - chunk.start <= 12.0 + TOLERANCE for chunk in chunks)
    assert not chunks[-1].forced


# ── Palabras ────────────────────────────────────────────────────────────────────

def test_a_word_ends_where_its_last_piece_ends_not_where_the_next_word_starts():
    pieces = [Piece("▁prof", 35.2, 0.24, math.log(0.939)), Piece("esi", 35.44, 0.16, 0.0),
              Piece("ón", 35.6, 0.16, 0.0), Piece(".", 35.76, 0.08, math.log(0.5)),
              Piece("▁Así", 36.18, 0.16, 0.0)]
    words = assemble_words(pieces, 0.0)
    assert [word.text for word in words] == ["profesión.", "Así"]
    profesion = words[0]
    assert _near(profesion.start, 35.2) and _near(profesion.model_end, 35.76) and _near(profesion.last_piece_start, 35.6)
    assert abs(profesion.confidence - 0.939) < 1e-6, "la puntuación no baja la confianza de la palabra"


def test_pieces_are_placed_at_their_chunk_offset_and_loose_punctuation_sticks_to_its_word():
    pieces = [Piece("▁¿", 0.1, 0.08, 0.0), Piece("▁Te", 0.2, 0.1, 0.0), Piece("▁dije", 0.4, 0.2, math.log(0.7)),
              Piece("▁?", 0.6, 0.08, 0.0)]
    words = assemble_words(pieces, 12.0)
    assert [word.text for word in words] == ["¿Te", "dije?"]
    assert _near(words[0].start, 12.2) and _near(words[1].model_end, 12.6)


def test_the_end_follows_the_voice_when_the_model_ends_the_word_too_early():
    # «profesión» en la transcripción del kit: el tramo terminaba en 35,54 s y el modelo no oyó el final.
    words = [_word("profesión.", 35.08, 35.48, last_piece_start=35.32), _word("Así", 36.5, 36.8)]
    voiced = _voiced(40.0, [(35.0, 35.59), (36.55, 36.8)])
    refined = refine_with_voice(words, voiced, TIMING)
    assert _near(refined[0].end, 35.59), refined[0]


def test_the_end_is_trimmed_where_the_voice_stops_when_the_last_piece_swallows_the_pause():
    # «trabajar.»: el último pedazo dura 1,44 s porque se come la pausa; la voz se apaga en 24,57 s.
    words = [_word("trabajar.", 24.23, 25.80, last_piece_start=24.4), _word("No", 26.0, 26.3)]
    voiced = _voiced(30.0, [(24.2, 24.57), (26.06, 26.3)])
    refined = refine_with_voice(words, voiced, TIMING)
    assert _near(refined[0].end, 24.57), refined[0]


def test_in_continuous_speech_a_word_ends_where_the_next_one_starts():
    words = [_word("hacer", 2.72, 2.96, last_piece_start=2.8), _word("en", 2.96, 3.12)]
    voiced = _voiced(4.0, [(2.7, 3.3)])
    refined = refine_with_voice(words, voiced, TIMING)
    assert _near(refined[0].end, refined[1].start) and _near(refined[1].start, 2.96)


def test_after_a_pause_the_start_moves_to_the_voice_and_a_lip_click_does_not_count():
    words = [_word("¿Te", 0.40, 0.96, last_piece_start=0.48), _word("imaginas", 1.2, 1.6)]
    voiced = _voiced(2.0, [(0.52, 0.54), (0.80, 1.10), (1.2, 1.6)])
    refined = refine_with_voice(words, voiced, TIMING)
    assert _near(refined[0].start, 0.75), refined[0]
    assert _near(refined[0].end, 1.10), refined[0]


def test_a_word_with_no_voice_around_keeps_the_model_times():
    words = [_word("eh", 5.0, 5.3, last_piece_start=5.1)]
    refined = refine_with_voice(words, _voiced(8.0, []), TIMING)
    assert _near(refined[0].start, 5.0) and _near(refined[0].end, 5.3)


def test_a_breath_does_not_count_as_speech_but_an_s_does():
    import numpy as np
    from voice_analysis import VoiceAnalysis, voice_windows
    from settings import SPEECH_SIBILANT_EXCESS_DB
    # ventanas: inhalación (agudos +14, sin voz), «s» (+32), vocal (voz +20), silencio
    analysis = VoiceAnalysis(energy=np.zeros(4), voice_band=np.array([2.0, 3.0, 20.0, 0.0]),
                             sibilant_band=np.array([14.0, 32.0, 5.0, 1.0]), floor_db=0.0, room_voice_db=0.0,
                             room_sibilant_db=0.0)
    assert list(voice_windows(analysis)) == [True, True, True, False], "para cortar, la respiración no es silencio"
    assert list(voice_windows(analysis, SPEECH_SIBILANT_EXCESS_DB)) == [False, True, True, False]


def test_in_a_quiet_room_a_breath_as_loud_as_an_s_is_told_apart_by_where_its_energy_is():
    import numpy as np
    from voice_analysis import VoiceAnalysis, speech_windows
    from settings import SPEECH_BREATH_MIN_SECONDS, SPEECH_SIBILANT_EXCESS_DB
    # ventanas de 10 ms: inhalación de 0,12 s (agudos +30, más fuerte entre 1 y 2,5 kHz), silencio, «s» (+32, casi nada
    # entre 1 y 2,5 kHz), vocal, silencio, «f» de 0,04 s (como la inhalación pero corta) y vocal. Como en IMG_4554
    # (24,1 s), la inhalación sube en los agudos tanto como la «s».
    breath, silence, s, vowel, f = 12, 1, 2, 2, 4
    voice = [4.0] * breath + [0.0] * silence + [3.0] * s + [25.0] * vowel + [0.0] * silence + [3.0] * f + [25.0] * vowel
    sibilant = [30.0] * breath + [2.0] * silence + [32.0] * s + [10.0] * vowel + [2.0] * silence + [28.0] * f + [10.0] * vowel
    breath_band = [36.0] * breath + [0.0] * silence + [14.0] * s + [20.0] * vowel + [0.0] * silence + [34.0] * f + [20.0] * vowel
    analysis = VoiceAnalysis(energy=np.zeros(len(voice)), voice_band=np.array(voice), sibilant_band=np.array(sibilant),
                             floor_db=0.0, room_voice_db=0.0, room_sibilant_db=0.0, breath_band=np.array(breath_band))
    speech = list(speech_windows(analysis, SPEECH_SIBILANT_EXCESS_DB, SPEECH_BREATH_MIN_SECONDS))
    assert speech[:breath + silence] == [False] * (breath + silence), "la inhalación no es habla"
    assert all(speech[breath + silence:breath + silence + s + vowel]), "la «s» y la vocal sí"
    tail = breath + silence + s + vowel + silence
    assert all(speech[tail:tail + f + vowel]), "una «f» corta es parte de la palabra aunque tenga la energía abajo"
    without_band = replace(analysis, breath_band=None)
    assert all(list(speech_windows(without_band, SPEECH_SIBILANT_EXCESS_DB, SPEECH_BREATH_MIN_SECONDS))[:breath]), (
        "un análisis sin la banda de la respiración no separa nada")


def test_a_word_the_model_put_in_the_silence_moves_to_the_voice_and_shares_it_by_letters():
    # «No importa» de EXEN6302: el modelo pone «No» de 25,80 a 26,12 y la voz arranca a las 26,06
    words = [_word("No", 25.80, 26.12), _word("importa", 26.12, 26.60, last_piece_start=26.44)]
    voiced = _voiced(28.0, [(26.06, 26.59)])
    before = refine_with_voice(words, voiced, TIMING)
    refined = refine_with_voice(words, voiced, EARLY_TIMING)
    assert _near(before[0].start, 25.80), "sin el ajuste, «No» queda en el silencio"
    assert _near(refined[0].start, 26.01), refined[0]
    no_share = refined[1].start - refined[0].start
    assert _near(refined[0].end, refined[1].start) and 0.08 <= no_share < refined[1].end - refined[1].start, refined
    assert _near(refined[1].end, 26.59), refined[1]


def test_two_words_before_the_voice_move_together_and_a_short_word_with_its_own_voice_stays():
    # «En el próximo» de IMG_4554: «En» y «el» enteras antes de la voz, que arranca a las 139,46
    words = [_word("En", 138.98, 139.30), _word("el", 139.30, 139.38), _word("próximo", 139.54, 139.94, 139.78)]
    refined = refine_with_voice(words, _voiced(141.0, [(139.46, 139.93)]), EARLY_TIMING)
    assert _near(refined[0].start, 139.41) and refined[0].start < refined[1].start < refined[2].start, refined
    assert all(word.end - word.start >= 0.08 - 1e-9 for word in refined), refined
    assert _near(refined[0].end, refined[1].start) and _near(refined[1].end, refined[2].start)
    # «la» dura 80 ms y su voz arranca en su segunda mitad: es suya, no se toca
    words = [_word("la", 79.99, 80.07), _word("inteligencia", 80.07, 80.71, 80.55)]
    refined = refine_with_voice(words, _voiced(82.0, [(80.02, 80.70)]), EARLY_TIMING)
    assert _near(refined[0].start, 79.99) and _near(refined[1].start, 80.07), refined


def test_a_moved_word_followed_by_a_pause_ends_where_its_voice_stops_not_at_the_next_word():
    # Hallazgo de Codex en el PR 13: «Hola» se estiraba por todo el silencio hasta «Adiós»
    words = [_word("Hola", 1.0, 1.2), _word("Adiós", 5.0, 5.4, last_piece_start=5.2)]
    refined = refine_with_voice(words, _voiced(6.0, [(1.3, 1.6), (5.0, 5.4)]), EARLY_TIMING)
    assert _near(refined[0].start, 1.25) and _near(refined[0].end, 1.60), refined[0]
    assert _near(refined[1].start, 5.0) and _near(refined[1].end, 5.4), refined[1]
    # dos palabras corridas antes de la pausa: se reparten esa voz y la segunda termina donde se apaga
    words = [_word("Y", 1.0, 1.1), _word("bueno", 1.1, 1.2), _word("Adiós", 5.0, 5.4, last_piece_start=5.2)]
    refined = refine_with_voice(words, _voiced(6.0, [(1.3, 1.7), (5.0, 5.4)]), EARLY_TIMING)
    assert _near(refined[0].start, 1.25) and _near(refined[0].end, refined[1].start), refined
    assert refined[1].start < refined[1].end and _near(refined[1].end, 1.70), refined[1]


def test_the_shared_span_ends_where_the_anchor_voice_stops_even_if_the_model_stretches_it():
    # Hallazgo de Codex en el PR 13: el último pedazo de «tú» se come la pausa (hasta 2,6 s) y la voz para a 1,7
    words = [_word("Hola", 1.0, 1.2), _word("tú", 1.2, 2.6)]
    refined = refine_with_voice(words, _voiced(4.0, [(1.3, 1.7)]), EARLY_TIMING)
    assert _near(refined[0].start, 1.25) and _near(refined[0].end, refined[1].start), refined
    assert refined[1].start <= 1.7 - 0.08 + 1e-9 and _near(refined[1].end, 1.7), refined[1]


def test_a_word_far_from_any_voice_keeps_the_model_times_even_with_the_early_word_fix():
    words = [_word("eh", 5.0, 5.3, last_piece_start=5.1), _word("bueno", 6.5, 6.9, last_piece_start=6.7)]
    refined = refine_with_voice(words, _voiced(8.0, [(6.5, 6.9)]), EARLY_TIMING)
    assert _near(refined[0].start, 5.0) and _near(refined[0].end, 5.3), refined[0]
    assert _near(refined[1].start, 6.5), refined[1]


def test_short_gaps_inside_the_voice_are_filled_and_edges_are_not():
    voiced = [False, True, False, False, True, False, False, False, False, False, True, False]
    assert close_short_gaps(voiced, 2) == [False, True, True, True, True, False, False, False, False, False, True, False]


def test_json_items_keep_the_kit_shape_plus_confidence():
    items = to_json_items([_word("hola", 1.234, 1.567, confidence=0.876)], 2, 2)
    assert items == [{"word": "hola", "start": 1.23, "end": 1.57, "conf": 0.88}]


# ── Glosario ────────────────────────────────────────────────────────────────────

def _glossary_file(folder, name, lines):
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as glossary_file:
        glossary_file.write("\n".join(lines) + "\n")
    return path


def test_a_multiword_variant_becomes_one_entry_with_its_punctuation_times_and_lowest_confidence():
    with tempfile.TemporaryDirectory() as folder:
        rules, problems = parse_glossary(_glossary_file(folder, "g.txt", ["cloud code | clod code => Claude Code"]))
    words = [_word("Uso", 1.0, 1.2), _word("¿Cloud", 1.2, 1.5, confidence=0.9), _word("code?", 1.5, 1.9, confidence=0.6),
             _word("hoy", 2.0, 2.2)]
    replaced, count = apply_glossary(words, rules)
    assert not problems and count == 1
    assert [word.text for word in replaced] == ["Uso", "¿Claude Code?", "hoy"]
    assert _near(replaced[1].start, 1.2) and _near(replaced[1].end, 1.9) and replaced[1].confidence == 0.6


def test_the_person_rule_wins_over_the_repo_and_kit_rules_and_missing_files_are_skipped():
    with tempfile.TemporaryDirectory() as folder:
        people = os.path.join(folder, "profiles")
        os.makedirs(people)
        _glossary_file(people, "guido.glossary.txt", ["guido asesor => guidoasesor.ia"])
        repo = _glossary_file(folder, "repo.txt", ["asesor => Asesor del repo"])
        kit = _glossary_file(folder, "kit.txt", ["guido => Guido del kit", "asesor => asesor del kit"])
        paths = glossary_paths("guido", people, repo, kit, ".glossary.txt")
        rules, problems, used = load_glossaries(paths + [os.path.join(folder, "no_existe.txt")])
        words = [_word("soy", 0.0, 0.2), _word("Guido", 0.2, 0.5), _word("asesor.", 0.5, 0.9)]
        replaced, _ = apply_glossary(words, rules)
    assert [word.text for word in replaced] == ["soy", "guidoasesor.ia."]
    assert len(used) == 3 and not problems


def test_the_real_glossaries_live_in_the_repo_next_to_the_profiles():
    from settings import PERSON_GLOSSARY_SUFFIX, PROFILES_FOLDER, REPO_GLOSSARY
    from transcribe import KIT_GLOSSARY
    person_glossary = glossary_paths("guido", PROFILES_FOLDER, REPO_GLOSSARY, KIT_GLOSSARY, PERSON_GLOSSARY_SUFFIX)[0]
    assert os.path.exists(os.path.join(os.path.dirname(person_glossary), "guido.md")), \
        f"el glosario de la persona tiene que ir al lado de su ficha: {person_glossary}"
    assert os.path.exists(REPO_GLOSSARY) and os.path.dirname(REPO_GLOSSARY) == repo_paths.TRANSCRIPTION_FOLDER
    assert os.path.basename(KIT_GLOSSARY) == "glossary.txt", "el glosario del kit conserva el nombre que le pone el kit"


def test_a_malformed_glossary_line_is_reported_and_the_rest_still_applies():
    with tempfile.TemporaryDirectory() as folder:
        rules, problems = parse_glossary(_glossary_file(folder, "g.txt", ["# comentario", "sin flecha", "a => b => c",
                                                                         " => vacío", "cap cut => CapCut"]))
    assert len(rules) == 1 and rules[0].replacement == "CapCut"
    assert [problem.split(":")[1] for problem in problems] == ["2", "3", "4"]


def test_append_rule_writes_one_line_that_parses_back():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "profiles", "x.glossary.txt")
        append_rule(path, ["guido acesor", "guido asesor"], "guidoasesor.ia")
        with open(path, "a", encoding="utf-8") as glossary_file:
            glossary_file.write("sin salto => al final")   # una línea sin \n: la próxima regla no se tiene que pegar
        append_rule(path, ["cap cut"], "CapCut")
        rules, problems = parse_glossary(path)
    assert not problems and [rule.replacement for rule in rules] == ["guidoasesor.ia", "al final", "CapCut"]
    assert rules[0].variants == (("guido", "acesor"), ("guido", "asesor"))


# ── Comandos, sin terminal (como los corre Claude) ─────────────────────────────

def test_without_files_and_without_a_terminal_it_exits_2_saying_what_is_missing():
    result = _run(PROGRAM)
    assert result.returncode == 2 and result.stdout == ""
    assert "falta el video o audio" in result.stderr and "ARCHIVO" in result.stderr


def test_it_names_every_missing_file_and_exits_2_before_loading_the_model():
    result = _run(PROGRAM, "no_existe_1.mp4", "no_existe_2.mp4")
    assert result.returncode == 2
    assert "no_existe_1.mp4" in result.stderr and "no_existe_2.mp4" in result.stderr
    assert "modelo" not in result.stderr.lower()


def test_with_json_a_usage_error_is_one_json_document_on_stdout():
    result = _run(PROGRAM, "--json", "no_existe.mp4")
    document = json.loads(result.stdout)
    assert result.returncode == 2 and result.stderr == ""
    assert document["ok"] is False and document["error"]["code"] == "uso"


def test_an_invalid_person_or_an_unknown_flag_is_a_usage_error_in_spanish():
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as media:
        media_path = media.name
    try:
        person = _run(PROGRAM, media_path, "--persona", "../otra")
        flag = _run(PROGRAM, "--salidaa", "x")
    finally:
        os.remove(media_path)
    assert person.returncode == 2 and "no es un nombre de ficha válido" in person.stderr
    assert flag.returncode == 2 and "no conozco: --salidaa" in flag.stderr


def test_help_is_plain_spanish_with_the_exit_codes_and_the_version_is_printed():
    help_result = _run(PROGRAM, "--help")
    version = _run(PROGRAM, "--version")
    assert help_result.returncode == 0 and "\033[" not in help_result.stdout
    assert "uso:" in help_result.stdout and "códigos de salida" in help_result.stdout and "--persona" in help_result.stdout
    assert version.returncode == 0 and version.stdout.strip().startswith("transcribe.py ")


def test_the_glossary_command_rejects_rules_with_arrows_and_missing_words():
    arrows = _run(GLOSSARY_PROGRAM, "a => b", "c")
    missing = _run(GLOSSARY_PROGRAM)
    assert arrows.returncode == 2 and "«=>»" in arrows.stderr
    assert missing.returncode == 2 and "faltan: mal, bien" in missing.stderr


def test_asking_for_the_file_repeats_until_it_exists():
    import transcribe
    from terminal_report import Reporter
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as media:
        media_path = media.name
    try:
        answers = io.StringIO(f"\nno_existe.mp4\n\"{media_path}\"\n")
        prompts, messages = io.StringIO(), io.StringIO()
        chosen = transcribe.ask_for_files(Reporter(messages, 1, force_plain=True), answers, prompts)
    finally:
        os.remove(media_path)
    assert chosen == [media_path]
    assert prompts.getvalue().count("¿Qué video o audio transcribo?") == 3
    assert "no encuentro «no_existe.mp4»" in messages.getvalue() and "✓ archivo ›" in messages.getvalue()


def test_person_comes_only_from_project_txt_or_the_explicit_profile():
    import transcribe
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, "proyecto.txt"), "w", encoding="utf-8") as project_file:
            project_file.write("para: Guido\nestilo: kinetic\n")
        assert transcribe.resolve_person(None, folder) == (None, None)
        with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project_file:
            project_file.write("para: juana\nestilo: ekia\n")
        current = transcribe.resolve_person(None, folder)
        cuts = os.path.join(folder, "cuts")
        os.makedirs(cuts)
        assert transcribe.resolve_person(None, cuts) == current
        explicit = transcribe.resolve_person("juan", folder)
        empty_folder = os.path.join(folder, "vacia")
        os.makedirs(empty_folder)
        nobody = transcribe.resolve_person(None, empty_folder)
    assert current == ("juana", "project.txt")
    assert explicit == ("juan", "--persona") and nobody == (None, None)


def test_an_owned_project_uses_a_separate_glossary_and_keeps_shared_rules():
    import transcribe
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project:
            project.write("para: guido/multitas\n")
        profile, _ = transcribe.resolve_person(None, folder)
        assert profile == "guido/multitas"
        paths = glossary_paths(profile, folder, "repo", "kit", ".glossary.txt")
        assert paths == [os.path.join(folder, "guido", "proyectos", "multitas", "glossary.txt"), "repo", "kit"]
        assert glossary_paths("guido", folder, "repo", "kit", ".glossary.txt")[0] != paths[0]
        for invalid in ("../fuera", "guido/otra/tercera", "guido/", "guido/.."):
            try:
                glossary_paths(invalid, folder, "repo", "kit", ".glossary.txt")
            except ValueError:
                continue
            raise AssertionError(f"Se aceptó una ruta de proyecto inválida {invalid}")


def test_agent_mode_comes_from_the_environment():
    import transcribe
    assert transcribe.is_agent_session({"CLAUDECODE": "1"})
    assert not transcribe.is_agent_session({"CLAUDECODE": "1", "TRANSCRIBE_AGENT": "0"})
    assert transcribe.is_agent_session({"TRANSCRIBE_AGENT": "1"})
    assert not transcribe.is_agent_session({})


# ── Synthetic voice timing ──────────────────────────────────────────────────────

def _synthetic_voice(duration, events, seed=3):
    """16 kHz audio: a very quiet room and spans («voice», a 150 Hz vowel with harmonics; «mouth», a broadband mouth
    noise; «s», an «s» between 3.5 and 7 kHz), events = [(start, end, kind, level)]."""
    import numpy as np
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


MOUTH_NOISE_LEVEL = 0.1 * 10 ** (-30 / 20)   # 30 dB below the voice, like the mouth noise of IMG_5022


def test_a_word_the_model_put_on_a_mouth_noise_moves_to_its_voice():
    # IMG_5022 (03/12/2026): «Con» started at 1.60 s, on a mouth noise 30 dB below the voice, and the voice started at
    # 1.975: the cut left 0.45 s of silence inside
    from transcriber import VOICE_TIMING, voice_masks_from_analysis
    from voice_analysis import analyze, speech_windows
    from settings import SPEECH_BREATH_MIN_SECONDS, SPEECH_SIBILANT_EXCESS_DB, ONSET_LEAD_SECONDS
    analysis = analyze(_synthetic_voice(3.0, [(0.50, 0.80, "mouth", MOUTH_NOISE_LEVEL), (1.0, 1.5, "voice", 0.1)]))
    assert any(speech_windows(analysis, SPEECH_SIBILANT_EXCESS_DB, SPEECH_BREATH_MIN_SECONDS)[55:75]), \
        "sin el ancla en la voz fuerte, el ruido de boca contaba como habla"
    speech = voice_masks_from_analysis(analysis).speech
    assert not any(speech[50:80]) and all(speech[100:150]), "el ruido de boca no es habla; la voz sí"
    refined = refine_with_voice([_word("Con", 0.55, 0.80), _word("algo", 1.05, 1.50)], speech, VOICE_TIMING)
    # The analysis sees the vowel about 20 ms early (its 32 ms frame): «Con» starts ~0.05 s before that, far from
    # the noise
    assert 1.0 - ONSET_LEAD_SECONDS - 0.03 <= refined[0].start <= 1.0, refined
    assert refined[0].end <= refined[1].start <= 1.5, refined


def test_a_soft_s_glued_to_the_voice_is_still_part_of_the_word():
    # An «s» at the start or the end is glued to the vowel and has much less energy in the voice band: it must still be
    # speech even though it does not reach the strong voice
    from transcriber import voice_masks_from_analysis
    from voice_analysis import analyze
    analysis = analyze(_synthetic_voice(3.0, [(0.93, 1.0, "s", 0.01), (1.0, 1.5, "voice", 0.1),
                                              (1.5, 1.62, "s", 0.01)]))
    speech = voice_masks_from_analysis(analysis).speech
    assert all(speech[94:99]) and all(speech[151:161]), "las dos «s» pegadas a la vocal son de la palabra"


def test_two_short_words_said_fast_after_a_pause_fit_in_their_voice():
    # «¿Qué le» in IMG_5086: 0.14 s of voice for both; with a 0.08 s minimum per word they did not fit and stayed on the
    # breath before (1.04–1.52 s)
    timing = replace(TIMING, max_early_shift=0.8, max_early_words=3, min_shared_word=0.05)
    voiced = _voiced(3.0, [(1.58, 1.68), (1.75, 2.10)])
    words = [_word("¿Qué", 1.08, 1.52), _word("le", 1.53, 1.67), _word("explicas", 1.68, 2.10)]
    refined = refine_with_voice(words, voiced, timing)
    assert refined[0].start >= 1.50 and refined[0].end <= refined[1].start <= 1.68, refined
    without = refine_with_voice(words, voiced, replace(timing, min_shared_word=0.0))
    assert without[0].start < 1.2, "sin achicar el mínimo quedaban los tiempos del modelo"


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
