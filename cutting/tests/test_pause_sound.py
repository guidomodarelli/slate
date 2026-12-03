"""Pruebas del sonido de las pausas: respiraciones (S3), fondo de las pausas y reductores de ruido (S1).

Correr con el Python del kit (no necesita pytest):  python cutting/tests/test_pause_sound.py

Se arman crudos sintéticos en carpetas temporales: «palabras» con tonos en la banda de la voz, una respiración (ruido
de agudos, sin voz, separada de la voz por un silencio), una «s» pegada al final de una palabra y el ruido suave de una
habitación. Las pruebas con los crudos reales se omiten si no están. Nada se escribe en «2 Crudos» ni en «3 Editados».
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

import cutting_paths  # noqa: E402
from checks import check_cuts  # noqa: E402
from cli_common import use_utf8_output  # noqa: E402
from cut_words import Word  # noqa: E402
from denoisers import (DenoiserError, align, arnndn_model_path, check_arnndn_model, estimate_delay,  # noqa: E402
                       longest_quiet_pause, read_denoised)
from media_probe import probe  # noqa: E402
from pause_audio import apply_plan  # noqa: E402
from quiet_pauses import plan_pauses  # noqa: E402
from thresholds import ANALYSIS_SAMPLE_RATE, FFMPEG  # noqa: E402
from voice_analysis import analyze, load_mono  # noqa: E402

use_utf8_output()

PROGRAM = os.path.join(CUTTING_FOLDER, "cut.py")
INSTALL_PROGRAM = os.path.join(CUTTING_FOLDER, "install_models.py")
AB_PROGRAM = os.path.join(CUTTING_FOLDER, "voice_ab.py")
RAW_FOLDER = os.path.join(cutting_paths.REPO_FOLDER, "2 Crudos")
SAMPLE_RATE = 48000
SECONDS = 6.0
WINDOW = 0.01
# Palabras: «hola» y «che» con una respiración entre medio; «vos» termina con una «s» suave pegada a la voz
WORDS = [Word("hola", 1.0, 1.6, 0.95), Word("che", 2.5, 3.1, 0.95), Word("vos", 3.6, 4.0, 0.95), Word("dale", 4.6, 5.0, 0.95)]
VOICED = [(1.0, 1.6), (2.5, 3.1), (3.6, 4.0), (4.6, 5.0)]
BREATH = (1.85, 2.25)
ATTACHED_S = (4.0, 4.18)
ROOM_AMPLITUDE = 0.0008


class Skipped(Exception):
    """La prueba no se puede correr en esta compu: se informa, no se cuenta como falla."""


def _band_noise(generator, count, low, high, amplitude):
    spectrum = np.fft.rfft(generator.normal(0, 1, count))
    frequencies = np.fft.rfftfreq(count, 1 / SAMPLE_RATE)
    spectrum[(frequencies < low) | (frequencies > high)] = 0
    noise = np.fft.irfft(spectrum, count)
    return amplitude * noise / np.sqrt(np.mean(noise ** 2))


def _audio(voiced=VOICED, breath=BREATH, attached_s=ATTACHED_S, hum=0.0):
    count = int(SECONDS * SAMPLE_RATE)
    times = np.arange(count) / SAMPLE_RATE
    generator = np.random.default_rng(11)
    audio = generator.normal(0, ROOM_AMPLITUDE, count) + hum * np.sin(2 * np.pi * 60 * times)
    for start, end in voiced:
        inside = (times >= start) & (times < end)
        audio[inside] += 0.2 * sum(np.sin(2 * np.pi * 220 * harmonic * times[inside]) / harmonic for harmonic in (1, 2, 3))
    for (start, end), amplitude in ((breath, 0.02), (attached_s, 0.004)):
        if start is None:
            continue
        inside = (times >= start) & (times < end)
        audio[inside] += _band_noise(generator, int(inside.sum()), 2500, 7000, amplitude)
    return audio.astype(np.float32)


def _analysis(audio):
    """El análisis de 10 ms a 16 kHz, como lo hace el verificador con el archivo."""
    return analyze(audio[::SAMPLE_RATE // ANALYSIS_SAMPLE_RATE].astype(np.float32))


def _sibilant_db(audio, start, end):
    piece = audio[int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)]
    spectrum = np.abs(np.fft.rfft(piece)) ** 2
    frequencies = np.fft.rfftfreq(len(piece), 1 / SAMPLE_RATE)
    return 10 * np.log10(spectrum[(frequencies >= 2500) & (frequencies < 7000)].sum() / len(piece) + 1e-20)


def _segment(audio, start, end):
    return audio[int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)]


def _write_crudo(folder, audio, name="crudo.wav"):
    raw = os.path.join(folder, name)
    path = os.path.join(folder, "audio.raw")
    audio.astype(np.float32).tofile(path)
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", path, raw], check=True)
    return raw


def _run(program, *arguments, environment=None):
    env = dict(os.environ, CUT_AGENT="1", **(environment or {}))
    env.pop("PYTHONIOENCODING", None)
    return subprocess.run([sys.executable, program, *arguments], capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, env=env)


# ── Respiraciones (S3) ──────────────────────────────────────────────────────────

def test_a_breath_between_two_words_is_found_and_lowered_to_the_room_with_fades():
    audio = _audio()
    plan = plan_pauses(_analysis(audio), WORDS)
    assert len(plan.breaths) == 1, plan.breaths
    breath = plan.breaths[0]
    assert abs(breath.start - BREATH[0]) <= 0.06 and abs(breath.end - BREATH[1]) <= 0.06, breath
    processed = apply_plan(audio[:, None], SAMPLE_RATE, plan)[:, 0]
    room = _sibilant_db(audio, 0.2, 0.8)
    before, after = _sibilant_db(audio, 1.95, 2.15), _sibilant_db(processed, 1.95, 2.15)
    assert before - after >= 15, (before, after)
    assert abs(after - room) <= 4, f"tiene que quedar al nivel de la habitación ({room:.1f} dB), quedó en {after:.1f} dB"
    steps = np.abs(np.diff(plan.breath_weight))
    assert steps.max() <= 0.51, "la respiración baja con un fundido, no de golpe"


def test_words_and_an_s_stuck_to_the_voice_are_never_touched():
    audio = _audio()
    plan = plan_pauses(_analysis(audio), WORDS)
    processed = apply_plan(audio[:, None], SAMPLE_RATE, plan)[:, 0]
    for start, end in VOICED + [ATTACHED_S]:
        assert np.array_equal(_segment(processed, start - 0.05, end + 0.05), _segment(audio, start - 0.05, end + 0.05)), (start, end)
    assert all(not (breath.start < ATTACHED_S[1] and ATTACHED_S[0] < breath.end) for breath in plan.breaths), \
        "una «s» pegada a la voz no es una respiración"


def test_a_breath_glued_to_the_next_word_is_left_alone():
    audio = _audio(breath=(2.1, 2.5))      # termina justo donde arranca la voz de «che»: puede ser una «s»
    plan = plan_pauses(_analysis(audio), WORDS)
    assert not plan.breaths, plan.breaths


def test_when_the_transcription_starts_a_word_on_a_breath_the_voice_still_decides():
    # X3: el modelo pone «podés» desde 1,85 s (la inhalación) y la voz arranca en 2,5 s, después de un silencio
    words = [WORDS[0], Word("podés", 1.85, 3.1, 0.6)] + WORDS[2:]
    audio = _audio()
    plan = plan_pauses(_analysis(audio), words)
    processed = apply_plan(audio[:, None], SAMPLE_RATE, plan)[:, 0]
    assert len(plan.breaths) == 1 and _sibilant_db(audio, 1.95, 2.1) - _sibilant_db(processed, 1.95, 2.1) >= 10
    assert np.array_equal(_segment(processed, 2.44, 3.15), _segment(audio, 2.44, 3.15)), "la voz de «podés» no se toca"


def test_the_background_of_the_pauses_goes_down_but_not_to_digital_silence():
    audio = _audio(breath=(None, None))
    plan = plan_pauses(_analysis(audio), WORDS, background_db=10, lower_breaths=False)
    processed = apply_plan(audio[:, None], SAMPLE_RATE, plan)[:, 0]
    before = 10 * np.log10(np.mean(_segment(audio, 1.8, 2.3) ** 2))
    after = 10 * np.log10(np.mean(_segment(processed, 1.8, 2.3) ** 2))
    assert 9 <= before - after <= 11, (before, after)
    assert np.array_equal(_segment(processed, 0.95, 1.65), _segment(audio, 0.95, 1.65))


def _video_project(folder):
    """Un crudo de video sintético (la imagen de prueba de ffmpeg con el audio de _audio) y su proyecto con la
    transcripción. Devuelve (crudo, carpeta del proyecto)."""
    crudos, project = os.path.join(folder, "crudos"), os.path.join(folder, "proyecto")
    os.makedirs(crudos)
    os.makedirs(project)
    raw = _write_crudo(crudos, _audio(), "clip.wav")
    video = os.path.join(crudos, "clip.mp4")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30", "-i", raw,
                    "-t", str(SECONDS), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-b:a", "256k", video], check=True)
    with open(os.path.join(project, "clip.words.json"), "w", encoding="utf-8") as words_file:
        json.dump([{"word": word.text, "start": word.start, "end": word.end, "conf": word.confidence} for word in WORDS],
                  words_file)
    return video, project


def _installed_model():
    """El modelo de arnndn instalado en esta compu (python cutting/install_models.py), o Skipped."""
    try:
        return check_arnndn_model(arnndn_model_path())
    except DenoiserError as error:
        raise Skipped(f"el modelo de arnndn no está instalado en esta compu ({error})")


def _level_db(samples, start, end):
    return 10 * np.log10(np.mean(samples[int(start * 16000):int(end * 16000)] ** 2) + 1e-20)


def test_the_plan_of_the_cut_lists_the_breaths_and_can_leave_them():
    with tempfile.TemporaryDirectory() as folder:
        _video_crudo, project = _video_project(folder)
        # --keep-pauses: this measures the sound of the pauses, which would be shortened without it (and the breath
        # would go away with the cut)
        lowered = _run(PROGRAM, _video_crudo, "--salida", project, "--tramo", "hola", "dale", "--json", "--keep-pauses")
        document = json.loads(lowered.stdout)
        cut_audio = load_mono(document["salidas"]["video"])
        verified = check_cuts(document["salidas"]["cuts"])
        left = _run(PROGRAM, _video_crudo, "--salida", project, "--tramo", "hola", "dale", "--plan", "--dejar-respiraciones")
        original_audio = load_mono(_video_crudo)
    assert lowered.returncode == 0 and len(document["respiraciones"]) == 1, lowered.stdout
    offset = document["tramos"][0]["inicio"]
    original_level = 10 * np.log10(np.mean(original_audio[int(1.95 * 16000):int(2.15 * 16000)] ** 2))
    cut_level = 10 * np.log10(np.mean(cut_audio[int((1.95 - offset) * 16000):int((2.15 - offset) * 16000)] ** 2))
    assert original_level - cut_level >= 10, (original_level, cut_level)
    assert verified.status == "ok", verified.detail
    assert left.returncode == 0 and "no se tocan (--dejar-respiraciones)" in left.stdout


# ── A/B y reductores de ruido (S1) ──────────────────────────────────────────────

def test_the_ab_lowers_the_breath_and_keeps_the_timbre():
    with tempfile.TemporaryDirectory() as folder:
        raw = _write_crudo(folder, _audio())
        words_path = os.path.join(folder, "crudo.words.json")
        with open(words_path, "w", encoding="utf-8") as words_file:
            json.dump([{"word": word.text, "start": word.start, "end": word.end, "conf": word.confidence} for word in WORDS],
                      words_file)
        result = _run(AB_PROGRAM, raw, "--transcripcion", words_path, "--salida", os.path.join(folder, "ab"), "--hasta", "6",
                      "--variantes", "tal_cual,respiraciones,pausas", "--json")
        document = json.loads(result.stdout)
        exist = all(os.path.exists(row["archivo"]) for row in document["variantes"])
    assert result.returncode == 0 and exist, result.stdout + result.stderr
    rows = {row["variante"]: row for row in document["variantes"]}
    assert rows["respiraciones"]["respiraciones_sobre_el_fondo_db"] <= rows["tal_cual"]["respiraciones_sobre_el_fondo_db"] - 10
    assert rows["respiraciones"]["timbre_cambio_maximo_db"] <= 0.2 and rows["pausas"]["timbre_cambio_maximo_db"] <= 0.2
    assert rows["pausas"]["ruido_pausas_db"] <= rows["respiraciones"]["ruido_pausas_db"] - 6, rows


def test_the_ab_measures_against_the_reference_even_when_it_is_not_first():
    with tempfile.TemporaryDirectory() as folder:
        raw = _write_crudo(folder, _audio())
        words_path = os.path.join(folder, "crudo.words.json")
        with open(words_path, "w", encoding="utf-8") as words_file:
            json.dump([{"word": word.text, "start": word.start, "end": word.end, "conf": word.confidence} for word in WORDS],
                      words_file)
        result = _run(AB_PROGRAM, raw, "--transcripcion", words_path, "--salida", os.path.join(folder, "ab"), "--hasta", "6",
                      "--variantes", "respiraciones,tal_cual", "--json")
        document = json.loads(result.stdout)
    assert result.returncode == 0, result.stdout + result.stderr
    rows = document["variantes"]
    assert [(row["letra"], row["variante"]) for row in rows] == [("A", "respiraciones"), ("B", "tal_cual")], rows
    assert rows[1]["timbre_cambio_maximo_db"] == 0 and rows[0]["archivo"].endswith("_A_respiraciones.wav")


def test_a_late_denoiser_is_put_back_in_time():
    generator = np.random.default_rng(3)
    reference = generator.normal(0, 0.1, SAMPLE_RATE * 3).astype(np.float32)
    late = np.concatenate([np.zeros(384, np.float32), reference])[:, None]
    assert estimate_delay(reference, late[:, 0], SAMPLE_RATE) == 384
    fixed = align(late, 384, len(reference))
    assert fixed.shape == (len(reference), 1) and np.array_equal(fixed[:, 0], reference)


def test_the_delay_of_a_short_audio_is_measured_without_failing():
    generator = np.random.default_rng(5)
    for seconds in (0.12, 0.5, 1.05):
        reference = generator.normal(0, 0.1, int(SAMPLE_RATE * seconds)).astype(np.float32)
        late = np.concatenate([np.zeros(240, np.float32), reference])[:len(reference)]
        assert estimate_delay(reference, late, SAMPLE_RATE) == 240, seconds
    tiny = np.ones(int(SAMPLE_RATE * 0.05), np.float32)
    assert estimate_delay(tiny, tiny, SAMPLE_RATE) == 0


def test_the_noise_sample_never_includes_a_breath_even_when_breaths_are_left():
    # Una pausa larga (2,0 a 4,0 s) con una respiración en el medio: la muestra del ruido es la pausa más larga sin ella
    words = [Word("hola", 0.5, 1.5, 0.95), Word("che", 4.0, 4.6, 0.95)]
    audio = _audio(voiced=[(0.5, 1.5), (4.0, 4.6)], breath=(2.7, 3.0), attached_s=(None, None))
    for lower in (True, False):
        plan = plan_pauses(_analysis(audio), words, lower_breaths=lower)
        start, end = longest_quiet_pause(plan)
        assert plan.breath_mask.any() and (end <= 2.7 or start >= 3.0), (lower, start, end)


def test_ffmpeg_denoisers_run_and_come_out_aligned_with_the_original():
    with tempfile.TemporaryDirectory() as folder:
        raw = _write_crudo(folder, _audio(hum=0.01))
        media = probe(raw, require_video=False)
        plan = plan_pauses(analyze(load_mono(raw)), WORDS)
        original = load_mono(raw)
        from cut_render import read_audio
        reference = read_audio(media)
        for name in ("afftdn_muestra", "anlmdn"):
            processed = read_denoised(media, name, plan, reference=reference)
            assert processed.shape == reference.shape, name
            assert estimate_delay(reference[:, 0], processed[:, 0], SAMPLE_RATE) == 0, name
        assert len(original) > 0


def test_arnndn_needs_its_model_and_checks_it():
    with tempfile.TemporaryDirectory() as folder:
        fake = os.path.join(folder, "std.rnnn")
        with open(fake, "w", encoding="utf-8") as model_file:
            model_file.write("rnnoise-nu model file version 1\n")
        for path, expected in ((os.path.join(folder, "no-esta.rnnn"), "install_models.py"), (fake, "no es el esperado")):
            try:
                check_arnndn_model(path)
                raise AssertionError(f"tenía que fallar con «{path}»")
            except DenoiserError as error:
                assert expected in str(error), str(error)


def test_a_relative_model_path_is_resolved_so_ffmpeg_gets_a_folder():
    # Codex en el PR 6: con SLATE_ARNNDN_MODEL=std.rnnn la carpeta del modelo quedaba vacía y ffmpeg no arrancaba.
    installed = arnndn_model_path()
    if not os.path.isfile(installed):
        raise Skipped("el modelo de arnndn no está instalado en esta compu")
    previous = os.getcwd()
    with tempfile.TemporaryDirectory() as folder:
        with open(installed, "rb") as source, open(os.path.join(folder, "std.rnnn"), "wb") as target:
            target.write(source.read())
        os.chdir(folder)
        try:
            resolved = check_arnndn_model("std.rnnn")
        finally:
            os.chdir(previous)
        assert os.path.isabs(resolved) and os.path.dirname(resolved), resolved


def test_unmeasurable_ab_values_become_null_so_the_json_is_valid():
    # Codex en el PR 6: un tramo sin respiraciones daba NaN y --json escribía un literal NaN.
    import voice_ab
    row = {"respiraciones_sobre_el_fondo_db": voice_ab.measured_value(float("nan")),
           "voz_db": voice_ab.measured_value(-23.456), "salto": voice_ab.measured_value(float("inf"))}
    assert row == {"respiraciones_sobre_el_fondo_db": None, "voz_db": -23.5, "salto": None}
    json.loads(json.dumps(row, allow_nan=False))
    import io
    table = io.StringIO()
    voice_ab.print_table([{"letra": "A", "variante": "tal_cual", "que_hace": "tal cual", "archivo": "a.wav",
                           "ruido_pausas_db": -50.0, "voz_db": -20.0, "voz_sobre_ruido_db": 30.0,
                           "salto_del_fondo_db": None, "respiraciones_sobre_el_fondo_db": None,
                           "timbre_cambio_maximo_db": 0.0, "timbre_por_octava_db": [0.0, None],
                           "ruido_por_octava_db": [None, 1.5]}], table)
    assert voice_ab.UNMEASURED_CELL in table.getvalue() and "1,5" in table.getvalue()


# ── Lo que eligió Guido (la D) y el modelo de arnndn ───────────────────────────

def test_the_d_that_guido_chose_is_what_the_cut_does_by_default():
    model = _installed_model()
    import cut
    options = cut.build_parser().parse_args(["clip.mp4"])
    assert options.bajar_fondo == 8 and options.quitar_ruido == "arnndn_50" and not options.dejar_respiraciones
    with tempfile.TemporaryDirectory() as folder:
        video, project = _video_project(folder)
        environment = {"SLATE_ARNNDN_MODEL": model}
        # --keep-pauses: this compares the background of the pauses, which would be shortened without it
        chosen = json.loads(_run(PROGRAM, video, "--salida", project, "--tramo", "hola", "dale", "--json", "--keep-pauses",
                                 environment=environment).stdout)
        plain = json.loads(_run(PROGRAM, video, "--salida", project, "--nombre", "clip_tal_cual", "--tramo", "hola", "dale",
                                "--bajar-fondo", "0", "--quitar-ruido", "ninguno", "--json", "--keep-pauses",
                                environment=environment).stdout)
        with open(chosen["salidas"]["cuts"], encoding="utf-8") as manifest_file:
            recorded = json.load(manifest_file)["opciones"]
        offset = chosen["tramos"][0]["inicio"]
        pause = (3.2 - offset, 3.5 - offset)    # entre «che» y «vos», lejos de las dos
        chosen_level = _level_db(load_mono(chosen["salidas"]["video"]), *pause)
        plain_level = _level_db(load_mono(plain["salidas"]["video"]), *pause)
    assert chosen["ok"] and not chosen["avisos"], chosen
    assert recorded["bajar_fondo_db"] == 8 and recorded["reductor_de_ruido"] == "arnndn_50" and recorded["bajar_respiraciones"]
    assert not recorded["avisos_del_sonido"]
    assert chosen_level <= plain_level - 8, (chosen_level, plain_level)


def test_without_the_model_the_cut_still_comes_out_with_a_clear_warning():
    with tempfile.TemporaryDirectory() as folder:
        video, project = _video_project(folder)
        result = _run(PROGRAM, video, "--salida", project, "--tramo", "hola", "dale", "--json",
                      environment={"SLATE_ARNNDN_MODEL": os.path.join(folder, "no-esta.rnnn")})
        document = json.loads(result.stdout)
        with open(document["salidas"]["cuts"], encoding="utf-8") as manifest_file:
            recorded = json.load(manifest_file)["opciones"]
        written = os.path.exists(document["salidas"]["video"])
    assert result.returncode == 0 and written, result.stdout
    assert len(document["avisos"]) == 1 and "install_models.py" in document["avisos"][0], document["avisos"]
    assert recorded["reductor_de_ruido"] is None and recorded["bajar_fondo_db"] == 8
    assert "install_models.py" in recorded["avisos_del_sonido"][0]


def test_the_installer_refuses_a_file_with_another_sha256_and_installs_nothing():
    with tempfile.TemporaryDirectory() as folder:
        fake = os.path.join(folder, "std.rnnn")
        with open(fake, "w", encoding="utf-8") as model_file:
            model_file.write("rnnoise-nu model file version 1" + chr(10))
        target = os.path.join(folder, "models", "arnndn", "std.rnnn")
        result = _run(INSTALL_PROGRAM, "--desde", fake, "--json", environment={"SLATE_ARNNDN_MODEL": target})
        document = json.loads(result.stdout)
        leftovers = os.listdir(os.path.dirname(target)) if os.path.isdir(os.path.dirname(target)) else []
        check = _run(INSTALL_PROGRAM, "--check", environment={"SLATE_ARNNDN_MODEL": target})
    assert result.returncode == 1 and not document["ok"] and "no es el modelo esperado" in document["error"]["message"]
    assert not leftovers, leftovers
    assert check.returncode == 1 and "no está" in check.stderr


def test_the_installer_copies_the_real_model_checking_its_sha256():
    model = _installed_model()
    with tempfile.TemporaryDirectory() as folder:
        target = os.path.join(folder, "models", "arnndn", "std.rnnn")
        installed = _run(INSTALL_PROGRAM, "--desde", model, environment={"SLATE_ARNNDN_MODEL": target})
        again = _run(INSTALL_PROGRAM, "--json", environment={"SLATE_ARNNDN_MODEL": target})
        check = _run(INSTALL_PROGRAM, "--check", environment={"SLATE_ARNNDN_MODEL": target})
        same = check_arnndn_model(target) == target
    assert installed.returncode == 0 and same, installed.stderr
    assert json.loads(again.stdout)["estado"] == "ya estaba", again.stdout
    assert check.returncode == 0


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
