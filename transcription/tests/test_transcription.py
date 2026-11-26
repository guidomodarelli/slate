"""Pruebas de la transcripción precisa.

Correr con el Python del kit (no necesita pytest):  python transcription/tests/test_transcription.py

Las pruebas con el modelo real usan el crudo de EXEN6302 («2 Crudos/EXEN6302.MP4», que no está en git): si no está
en esta compu, o falta el modelo del kit, se omiten y lo dicen. Nada se escribe en «2 Crudos» ni en «3 Editados».
"""
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import traceback

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import repo_paths  # noqa: E402,F401
from cli_common import use_utf8_output  # noqa: E402
from glossary import append_rule, apply_glossary, glossary_paths, load_glossaries, parse_glossary  # noqa: E402
from word_timing import (Piece, TranscribedWord, VoiceTiming, assemble_words, close_short_gaps,  # noqa: E402
                      refine_with_voice, to_json_items)
from audio_chunks import split_into_chunks  # noqa: E402
from thresholds import FFMPEG  # noqa: E402

use_utf8_output()

PROGRAM = os.path.join(repo_paths.TRANSCRIPTION_FOLDER, "transcribe.py")
GLOSSARY_PROGRAM = os.path.join(repo_paths.TRANSCRIPTION_FOLDER, "add_glossary_rule.py")
RAW_EXEN6302 = os.path.join(repo_paths.REPO_FOLDER, "2 Crudos", "EXEN6302.MP4")
WINDOW = 0.01
TIMING = VoiceTiming(window_seconds=WINDOW, max_end_extension=0.5, max_onset_delay=0.45, min_onset_run=0.03,
                     onset_lead=0.05, min_word=0.08)
TOLERANCE = 0.011
# Tramos del crudo que forman el corte de las versiones 3 y 5 (los de EXEN6302_corte_v3.cortes.json, que pasaron la
# auditoría). La v2 cortaba el séptimo tramo en 35,49 s, adentro de «profesión».
GOOD_SEGMENTS = [[0.42, 6.6], [6.9333, 13.6667], [14.2, 20.1333], [20.5333, 23.2667], [23.4, 24.9333], [25.7, 29.9],
                 [30.1667, 35.8], [36.0667, 40.42]]
V2_PROFESION_CUT = 35.49
_cache = {}


class Skipped(Exception):
    """La prueba no se puede correr en esta compu (falta el crudo o el modelo): se informa, no se cuenta como falla."""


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
    assert os.path.basename(KIT_GLOSSARY) == "glosario.txt", "el glosario del kit conserva el nombre que le pone el kit"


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


def test_the_person_comes_from_project_txt_or_the_old_proyecto_txt_and_the_agent_mode_from_the_environment():
    import transcribe
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, "proyecto.txt"), "w", encoding="utf-8") as project_file:
            project_file.write("para: Guido\nestilo: kinetic\n")
        legacy = transcribe.resolve_person(None, folder)
        with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project_file:
            project_file.write("para: juana\nestilo: emi_classic\n")
        current = transcribe.resolve_person(None, folder)
        explicit = transcribe.resolve_person("juan", folder)
        empty_folder = os.path.join(folder, "vacia")
        os.makedirs(empty_folder)
        nobody = transcribe.resolve_person(None, empty_folder)
    assert legacy == ("guido", "proyecto.txt"), "un proyecto anterior se sigue leyendo"
    assert current == ("juana", "project.txt"), "si están los dos, gana el nombre nuevo"
    assert explicit == ("juan", "--persona") and nobody == (None, None)
    assert transcribe.is_agent_session({"CLAUDECODE": "1"})
    assert not transcribe.is_agent_session({"CLAUDECODE": "1", "TRANSCRIBE_AGENT": "0"})
    assert transcribe.is_agent_session({"TRANSCRIBE_AGENT": "1"})
    assert not transcribe.is_agent_session({})


# ── Con el modelo real y el crudo de EXEN6302 ───────────────────────────────────

def _real_transcription():
    if not os.path.exists(RAW_EXEN6302):
        raise Skipped(f"no está el crudo «{os.path.relpath(RAW_EXEN6302, repo_paths.REPO_FOLDER)}» en esta compu")
    from speech_model import load_recognizer, missing_model_files
    if missing_model_files():
        raise Skipped("falta el modelo de transcripción del kit")
    if "exen6302" not in _cache:
        from transcriber import transcribe_file
        _cache["exen6302"] = transcribe_file(RAW_EXEN6302, load_recognizer(), [])
    return _cache["exen6302"]


def test_real_raw_profesion_ends_where_the_voice_stops_and_no_chunk_splits_a_word():
    transcription = _real_transcription()
    profesion = next(word for word in transcription.words if word.text.startswith("profesión"))
    assert 35.50 <= profesion.end <= 35.70, f"«profesión» termina en {profesion.end:.2f} s (la voz se apaga en ≈35,59)"
    for chunk in transcription.chunks[:-1]:
        inside = [word.text for word in transcription.words if word.start < chunk.end < word.end]
        assert not inside, f"el tramo que termina en {chunk.end:.2f} s parte «{inside}»"
    doubtful = {word.text.strip(".,") for word in transcription.doubtful}
    assert {"enseñar", "usar"} <= doubtful, f"«enseñar usar» (falta la «a») tiene que salir dudosa: {sorted(doubtful)}"


def test_the_verifier_with_the_new_times_still_passes_the_good_cuts_and_catches_the_v2_cut():
    transcription = _real_transcription()
    from voice_analysis import analyze, load_mono
    from checks import Word, find_cut_problems
    analysis = analyze(load_mono(RAW_EXEN6302))
    words = [Word(word.text, word.start, word.end) for word in transcription.words]
    assert find_cut_problems(analysis, words, GOOD_SEGMENTS) == []
    v2_segments = [segment[:] for segment in GOOD_SEGMENTS]
    v2_segments[6][1] = V2_PROFESION_CUT
    problems = find_cut_problems(analysis, words, v2_segments)
    assert len(problems) == 1 and "profesión" in problems[0], problems


def test_the_command_transcribes_an_excerpt_end_to_end_with_json():
    _real_transcription()
    with tempfile.TemporaryDirectory() as folder:
        excerpt = os.path.join(folder, "fragmento.wav")
        subprocess.run([FFMPEG, "-v", "error", "-ss", "30", "-t", "6.5", "-i", RAW_EXEN6302, "-vn", "-ac", "1", excerpt],
                       check=True)
        result = _run(PROGRAM, excerpt, "--salida", os.path.join(folder, "salida"), "--json")
        document = json.loads(result.stdout)
        item = document["archivos"][0]
        with open(item["words"], encoding="utf-8") as words_file:
            words = json.load(words_file)
        text_exists = os.path.exists(item["txt"])
    assert result.returncode == 0 and document["ok"] and text_exists, result.stderr
    profesion = next(word for word in words if word["word"].startswith("profesión"))
    assert 5.45 <= profesion["end"] <= 5.75 and set(profesion) == {"word", "start", "end", "conf"}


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
