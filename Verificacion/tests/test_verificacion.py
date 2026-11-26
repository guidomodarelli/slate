"""Pruebas del verificador de reels y del hook que bloquea subidas sin verificar.

Correr con el Python del kit (no necesita pytest):  python Verificacion/tests/test_verificacion.py
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import traceback

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from audio_voz import analyze  # noqa: E402
from chequeos import ERROR, OK, Word, find_cut_problems, find_ending_problems, verify_reel  # noqa: E402
from hook_antes_de_subir import EXIT_ALLOW, EXIT_BLOCK, find_uploads, run  # noqa: E402
from informe import Reporter  # noqa: E402
from umbrales import ANALYSIS_SAMPLE_RATE, FFMPEG  # noqa: E402

ROOM_TONE_AMPLITUDE = 0.002


def _audio(duration, events):
    """Audio sintético: ruido de habitación y tramos de «voice» (vocal con armónicos), «rumble» (golpe grave de
    60 Hz) o «hiss» (una «s»: ruido agudo). events = [(inicio, fin, tipo)]."""
    rng = np.random.default_rng(7)
    samples = rng.normal(0, ROOM_TONE_AMPLITUDE, int(duration * ANALYSIS_SAMPLE_RATE)).astype(np.float32)
    seconds = np.arange(len(samples)) / ANALYSIS_SAMPLE_RATE
    for start, end, kind in events:
        span = (seconds >= start) & (seconds < end)
        if kind == "voice":
            samples[span] += sum(amplitude * np.sin(2 * np.pi * frequency * seconds[span])
                                 for frequency, amplitude in ((220, 0.08), (440, 0.05), (660, 0.03)))
        elif kind == "rumble":
            samples[span] += 0.08 * np.sin(2 * np.pi * 60 * seconds[span])
        elif kind == "hiss":
            samples[span] += np.diff(rng.normal(0, 0.05, span.sum() + 1)).astype(np.float32)
    return analyze(samples)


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


def test_ending_must_leave_the_last_word_complete():
    duration = 3.0
    cut_short = _audio(duration, [(0.5, 1.0, "voice"), (2.4, 3.0, "voice")])
    assert len(find_ending_problems(cut_short, duration, [Word("seguime", 2.4, 2.95)])) == 2
    with_air = _audio(duration, [(0.5, 1.0, "voice"), (2.0, 2.5, "voice")])
    assert find_ending_problems(with_air, duration, [Word("seguime", 2.0, 2.5)]) == []


def test_finds_uploads_in_the_bash_commands_claude_uses():
    command = ('cd "/c/Users/guido/Documents/Editar con IA/3 Editados/EXEN6302" && cp a.json reel_v5.words.json && '
               '~/editar-con-ia/python/Scripts/python.exe ~/editar-con-ia/herramientas/doom.py subir reel_v5.mp4 '
               '--titulo "Presentación · v5" --carpeta Reels --skill reel --transcripcion reel_v5.words.json 2>&1 | tail -1')
    uploads = find_uploads(command, "C:/otra/carpeta")
    assert len(uploads) == 1
    video, transcription = uploads[0]
    assert video.replace("\\", "/").endswith("Editar con IA/3 Editados/EXEN6302/reel_v5.mp4")
    assert transcription.replace("\\", "/").endswith("EXEN6302/reel_v5.words.json")


def test_finds_uploads_in_powershell_commands():
    command = ('& "$HOME\\editar-con-ia\\python\\Scripts\\python.exe" "$HOME\\editar-con-ia\\herramientas\\doom.py" subir '
               '"C:\\Users\\guido\\Videos\\reel_v1.mp4" --titulo "v1" --transcripcion "C:\\Users\\guido\\Videos\\reel_v1.words.json"')
    video, transcription = find_uploads(command, "C:\\", powershell=True)[0]
    assert video.replace("\\", "/").endswith("Videos/reel_v1.mp4")
    assert transcription.replace("\\", "/").endswith("Videos/reel_v1.words.json")


def test_hook_ignores_commands_that_do_not_upload():
    assert run({"tool_name": "Bash", "tool_input": {"command": "ls -la"}}) == (EXIT_ALLOW, "")


def _synthetic_reel(folder, name, voiced_spans):
    """Video real de 2 s (1080×1920) con un tono que hace de voz en los tramos dados y silencio en el resto."""
    path = os.path.join(folder, name)
    voiced = "+".join(f"between(t,{start},{end})" for start, end in voiced_spans)
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=1080x1920:d=2:r=25",
                    "-f", "lavfi", "-i", "sine=frequency=220:duration=2",
                    "-af", f"volume='if({voiced},1,0)':eval=frame", "-map", "0:v", "-map", "1:a",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-t", "2", path], check=True)
    return path


def test_hook_blocks_an_upload_whose_last_word_is_cut_and_allows_a_good_one():
    with tempfile.TemporaryDirectory() as folder:
        _synthetic_reel(folder, "cortado.mp4", [(0.2, 0.8), (1.3, 2.0)])
        _synthetic_reel(folder, "bien.mp4", [(0.2, 0.8), (1.0, 1.4)])
        for name, expected in (("cortado.mp4", EXIT_BLOCK), ("bien.mp4", EXIT_ALLOW)):
            command = f'cd "{folder}" && python doom.py subir {name} --titulo prueba'
            exit_code, message = run({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": folder})
            assert exit_code == expected, f"{name}: esperaba {expected} y dio {exit_code}\n{message}"
        results, sheet = verify_reel(os.path.join(folder, "bien.mp4"))
        assert os.path.exists(sheet)
        assert {result.name: result.status for result in results}["Formato"] == OK


def test_plain_report_has_no_color_codes():
    buffer = io.StringIO()
    reporter = Reporter(buffer)
    reporter.step("Formato y peso")
    reporter.results([type("Result", (), {"name": "Final", "status": ERROR, "detail": "palabra cortada"})()])
    reporter.summary([type("Result", (), {"name": "Final", "status": ERROR, "detail": ""})()])
    output = buffer.getvalue()
    assert "\033[" not in output and "palabra cortada" in output and "[1/5]" in output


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
