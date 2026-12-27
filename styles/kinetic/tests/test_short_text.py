"""A short reel without a voice, rendered end to end and accepted by the same verifier and upload hook."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pytest

from test_automatic import ENGINE, diagnosis

VERIFICATION = ENGINE.parents[1] / "verification"
LINES = ["Nadie te enseña a cobrar", "Cobrá la mitad antes de empezar"]


def take(path, seconds, *, sound=None, size="1080x1920", rate=25):
    from video_io import FFMPEG

    command = [FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}:r={rate}:d={seconds}"]
    if sound:
        command += ["-f", "lavfi", "-i", sound, "-c:a", "aac", "-shortest"]
    subprocess.run([*command, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def run_short(folder, job):
    path = folder / "job.json"
    path.write_text(json.dumps(job), encoding="utf-8")
    return subprocess.run([sys.executable, str(ENGINE / "short_text.py"), str(path)], capture_output=True, text=True,
                          encoding="utf-8")


def verify(reel):
    sys.path.append(str(VERIFICATION))
    from checks import verify_reel

    return verify_reel(str(reel), director_sheets=False)[0]


def loudness(reel):
    from checks import measure_loudness

    return measure_loudness(str(reel))


@pytest.fixture(scope="module")
def muted_piece(tmp_path_factory):
    folder = tmp_path_factory.mktemp("short")
    source = take(folder / "toma.mp4", 17)
    job = dict(input=str(source), output=str(folder / "v1.mp4"), lines=LINES, series_counter={"day": 8, "total": 22},
               comment={"text": "¿Cómo cobrás por adelantado?"})
    before = source.read_bytes()
    result = run_short(folder, job)
    assert result.returncode == 0, result.stdout + result.stderr
    assert source.read_bytes() == before, diagnosis("cambió la toma original", "se pierde el crudo", "short_text.py")
    return folder / "v1.mp4", job


def test_a_long_mute_take_becomes_a_fifteen_second_piece_with_its_records(muted_piece):
    from checks import probe_video

    reel, _ = muted_piece
    info = probe_video(str(reel))
    assert abs(info["duration"] - 15) < 0.1 and info["has_audio"] and loudness(reel) <= -60, diagnosis(
        f"salió {info}", "se usan los primeros 15 s y una pista muda válida", "short_text.py"
    )
    assert json.loads(reel.with_suffix(".words.json").read_text()) == []
    layout = json.loads(reel.with_suffix(".layout.json").read_text())
    assert layout["silent_text"] is True and not any(element["kind"] == "face" for element in layout["elements"]), diagnosis(
        "falta la marca de pieza sin voz o inventó una cara", "el verificador la toma como hablada", "short_text.py"
    )
    texts = [element["label"] for element in layout["elements"] if element["kind"] == "text"]
    assert [word.casefold() for word in texts] == " ".join(LINES).casefold().split(), diagnosis(
        f"las frases quedaron {texts}", "tienen que salir completas y en orden", "short_text.py"
    )


def test_the_verifier_says_what_does_not_apply_and_measures_the_reading(muted_piece):
    from results import ERROR, INFO, OK, WARNING

    reel, _ = muted_piece
    results = {result.name: result for result in verify(reel)}
    assert not [result for result in results.values() if result.status in (ERROR, WARNING)], diagnosis(
        f"quedaron problemas {[(item.name, item.detail) for item in results.values() if item.status in (ERROR, WARNING)]}",
        "una pieza sin voz bien hecha no se puede subir", "short_text.py"
    )
    for name in ("Volumen", "Final", "Cortes", "Ruido", "Capas"):
        assert results[name].status == INFO and "no aplica" in results[name].detail, diagnosis(
            f"«{name}» no dice que no aplica ({results[name]})", "parece revisado", "short_text.py"
        )
    assert results["Lectura"].status == OK and results["Duración"].status == OK


@pytest.mark.parametrize("seconds", [15.4, 15.04, 15.0, 8.06, 8.04, 7.16])
def test_the_face_is_followed_in_every_frame_that_is_rendered(tmp_path, monkeypatch, seconds):
    """Only the detector is replaced (the test take has no face): it answers one center per frame, as the real one does."""
    import short_text
    from constants import FRAMES_PER_SECOND
    from video_io import probe_duration

    source = take(tmp_path / "toma.mp4", seconds, size="270x480", rate=50)
    path = tmp_path / "job.json"
    path.write_text(json.dumps(dict(input=str(source), output=str(tmp_path / "v1.mp4"), lines=LINES[:1])), encoding="utf-8")
    monkeypatch.setattr(short_text, "detect_eyes", lambda video, duration, progress:
                        ([(540, 900)] * int(duration * FRAMES_PER_SECOND), [170]))
    prepared = short_text._prepared_take(short_text.read_job(path), tmp_path)
    track, _, _ = short_text._faces(prepared, None)
    rendered = int(probe_duration(prepared) * FRAMES_PER_SECOND)
    assert len(track) == rendered <= 15 * FRAMES_PER_SECOND, diagnosis(
        f"una toma de {seconds} s se renderiza con {rendered} cuadros y la cara se siguió en {len(track)}",
        "el render falla o la pieza pasa los 15 s y no se puede subir", "_prepared_take y _faces en short_text.py")


def upload_hook(reel):
    sys.path.append(str(VERIFICATION))
    from pre_upload_hook import run

    command = f'python "{Path.home()}/ekia/tools/reloop.py" upload "{reel}" --title v1 --skill reel'
    return run({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(reel.parent)})


def test_the_upload_hook_accepts_the_marked_piece_and_still_blocks_the_rest(muted_piece, tmp_path):
    reel, _ = muted_piece
    assert upload_hook(reel) == (0, "")
    from reel_contracts import VIDEO_DIGEST  # upload_hook adds the verification path.

    def copied(name):
        for source in reel.parent.glob("v1.*"):
            if source.is_file():
                shutil.copy(source, tmp_path / (name + source.name[2:]))
        return tmp_path / f"{name}.mp4", tmp_path / f"{name}.layout.json"

    unmarked, record = copied("unmarked")
    record.write_text(json.dumps(json.loads(record.read_text()) | {"silent_text": False}))
    code, message = upload_hook(unmarked)
    assert code == 2 and "Cortes" in message, diagnosis("pasó un reel mudo sin marca", "nadie vio que falta la voz", "short_text.py")

    spoken, _ = copied("spoken")
    spoken.with_suffix(".words.json").write_text(json.dumps([{"word": "Hola", "start": 0.1, "end": 0.5}]))
    code, message = upload_hook(spoken)
    assert code == 2 and "Pieza sin voz" in message, diagnosis("se saltearon los controles de la voz", "la marca no es un atajo", "short_text.py")

    stale, _ = copied("stale")
    sound_path = stale.with_suffix(".sound.json")
    sound_path.write_text(json.dumps(json.loads(sound_path.read_text()) | {VIDEO_DIGEST: "0" * 64}))
    code, message = upload_hook(stale)
    assert code == 2 and "no corresponde al MP4" in message and "No pude verificar" not in message, message

    other, _ = copied("other")
    with other.open("ab") as video:
        video.write(b"\0")
    code, message = upload_hook(other)
    assert code == 2 and "Pieza sin voz" in message, diagnosis("aceptó el layout de otro MP4", "la marca es de un video", "short_text.py")


def test_music_leads_the_mix_at_the_usual_volume(tmp_path):
    source = take(tmp_path / "toma.mp4", 7.2, sound="sine=frequency=200:duration=7.2,volume=0.02")
    music = tmp_path / "tema.wav"
    from video_io import FFMPEG

    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=880:duration=3", str(music)], check=True)
    job = dict(input=str(source), output=str(tmp_path / "v1.mp4"), lines=LINES[:1], music=str(music), text_zone="bottom")
    result = run_short(tmp_path, job)
    assert result.returncode == 0, result.stdout + result.stderr
    assert abs(loudness(tmp_path / "v1.mp4") + 14) <= 2.5, diagnosis("la música quedó fuera de volumen", "suena distinto al resto", "sound.py")
    layout = json.loads((tmp_path / "v1.layout.json").read_text())
    tops = [box[2] for element in layout["elements"] if element["kind"] == "text" for box in element["boxes"]]
    assert min(tops) > 900, diagnosis("no respetó text_zone", "el texto va en el lugar libre de la toma", "short_text.py")
    record = json.loads((tmp_path / "v1.sound.json").read_text())
    assert record["music"][0]["file"] == "tema.wav" and record["voice_reference_dbfs"] is None


@pytest.mark.parametrize(
    "case,code,expected",
    [
        ("short", 2, "7 s"),
        ("reading", 2, "se tarda"),
        ("lines", 2, "lines"),
        ("zone", 2, "text_zone"),
        ("landscape", 2, "vertical"),
        ("existing", 2, "existe"),
        ("music", 2, "music"),
        ("damaged", 1, "toma.mp4"),
    ],
)
def test_an_impossible_piece_is_rejected_before_rendering(tmp_path, case, code, expected):
    source = tmp_path / "toma.mp4"
    job = dict(input=str(source), output=str(tmp_path / "v1.mp4"), lines=list(LINES))
    if case == "damaged":
        source.write_bytes(b"roto")
    else:
        take(source, 5 if case == "short" else 7, size="640x360" if case == "landscape" else "270x480")
    if case == "reading":
        job["lines"] = ["palabra " * 12, "otra " * 8]
    elif case == "lines":
        job["lines"] = ["una", "dos", "tres"]
    elif case == "zone":
        job["text_zone"] = "left"
    elif case == "existing":
        (tmp_path / "v1.layout.json").write_text("{}")
    elif case == "music":
        job["music"] = str(source)
    result = run_short(tmp_path, job)
    assert result.returncode == code and expected in result.stderr and "Traceback" not in result.stderr, diagnosis(
        f"«{case}» dio {result.returncode} ({result.stderr})", "no se explica antes de gastar un render", "short_text.py"
    )
    assert not (tmp_path / "v1.mp4").exists()


def test_the_text_leaves_the_chosen_zone_when_it_covers_the_face():
    from short_text import choose_zone

    faces = {frame: (300, 230, 760, 760) for frame in range(175)}
    blocks, zone = choose_zone([("Nadie te enseña a cobrar", 0, 7)], "top", faces, 7)
    assert zone != "top" and blocks, diagnosis("el texto tapa la cara", "la persona no se ve", "short_text.py")
    everywhere = {frame: (100, 200, 1000, 1460) for frame in range(175)}
    with pytest.raises(ValueError, match="cara"):
        choose_zone([("Nadie te enseña a cobrar", 0, 7)], "top", everywhere, 7)


def test_a_long_phrase_keeps_a_readable_size_and_one_too_long_is_rejected():
    from safe_layout import block_box, intrusions
    from short_text import ZONES, phrase_block

    text = "Dejé de trabajar gratis el día que entendí que cobrar por adelantado también es cuidar al cliente"
    for zone in ZONES:
        block = phrase_block(text, 0, 8, 8, zone)
        assert not intrusions(block_box(block)) and " ".join(word.text for word in block.words) == text, diagnosis(
            f"no entra en {zone}", "queda debajo de Instagram o se pierde texto", "short_text.py"
        )
        inks = [word.image.getchannel("A").point(lambda alpha: 255 if alpha > 200 else 0).getbbox() for word in block.words]
        assert min(ink[3] - ink[1] for ink, word in zip(inks, block.words) if len(word.text) > 5) >= 28, diagnosis(
            f"la letra quedó chica en {zone}", "no se lee en el celular", "short_text.py"
        )
    with pytest.raises(ValueError, match="no entra"):
        phrase_block("administrativamente " * 30, 0, 15, 15, "center")


def test_a_silent_take_never_gets_its_room_noise_amplified():
    from sound import SAMPLE_RATE, silent_mix

    hiss = np.random.default_rng(1).normal(0, 10 ** (-62 / 20), (SAMPLE_RATE * 2, 2)).astype(np.float32)
    mix, _ = silent_mix(hiss, None, None, SAMPLE_RATE * 2)
    assert not mix.any(), diagnosis("sube 45 dB el ruido de la habitación", "la pieza muda soplaría", "sound.py")
    tone = hiss * 100
    mix, _ = silent_mix(tone, None, None, SAMPLE_RATE * 3)
    assert len(mix) == SAMPLE_RATE * 3 and mix[: SAMPLE_RATE].any()


def test_a_brief_sound_of_the_action_is_heard_in_a_quiet_take():
    from sound import SAMPLE_RATE, silent_mix

    quiet = np.random.default_rng(1).normal(0, 10 ** (-62 / 20), (SAMPLE_RATE * 10, 2)).astype(np.float32)
    knock = SAMPLE_RATE // 5
    time = np.arange(knock) / SAMPLE_RATE
    action = quiet.copy()
    action[SAMPLE_RATE * 4 : SAMPLE_RATE * 4 + knock] += (0.3 * np.sin(2 * np.pi * 300 * time)[:, None]).astype(np.float32)
    mix, _ = silent_mix(action, None, None, len(action))
    assert np.array_equal(mix, action), diagnosis(
        "borró un golpe de 0,2 s", "sin música se oye el sonido de la toma, también si es breve", "silent_mix en sound.py")
    music = np.repeat(0.5 * np.sin(2 * np.pi * 900 * np.arange(len(action)) / SAMPLE_RATE)[:, None], 2, axis=1).astype(np.float32)
    mix, _ = silent_mix(action, music, -20, len(action), "tema.wav")
    bed = np.abs(mix - action)[SAMPLE_RATE:-SAMPLE_RATE].max()
    assert 0.005 < bed < 0.1, diagnosis(
        f"la música quedó en {bed:.5f}", "su nivel se mide contra lo que suena, no contra el silencio", "silent_mix en sound.py")
    bump = quiet.copy()
    bump[SAMPLE_RATE : SAMPLE_RATE + knock] *= 10
    assert not silent_mix(bump, None, None, len(bump))[0].any(), diagnosis(
        "un roce apenas audible conservó el ruido de la habitación", "la pieza muda soplaría", "silent_mix en sound.py")


def test_an_explicit_music_level_keeps_the_take_and_puts_the_music_under_it():
    from sound import SAMPLE_RATE, silent_mix

    time = np.arange(SAMPLE_RATE * 3) / SAMPLE_RATE
    take = np.repeat(0.2 * np.sin(2 * np.pi * 200 * time)[:, None], 2, axis=1).astype(np.float32)
    music = np.repeat(0.5 * np.sin(2 * np.pi * 900 * time)[:, None], 2, axis=1).astype(np.float32)
    mix, record = silent_mix(take, music, -20, len(take), "tema.wav")
    bed = mix - take
    assert 0 < np.abs(bed[SAMPLE_RATE:-SAMPLE_RATE]).max() < 0.05 and record.above_voice_db <= -15, diagnosis(
        "la música no quedó debajo de la toma", "se pidió conservar el sonido de la toma", "sound.py"
    )
