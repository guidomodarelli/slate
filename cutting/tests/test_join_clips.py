"""Tests for joining cut clips (cutting/join_clips.py and cutting/clip_join.py).

Run with the kit's Python (no pytest needed):  python cutting/tests/test_join_clips.py

They build real synthetic raw footage and clips with ffmpeg in a temporary folder (a tone in the voice band as a
«word», with silence around it), with the cuts list and the transcript that cut.py leaves next to each clip, join them
with the real tool and inspect the result: the video (frames, frame rate, sound), the picture of the swapped piece,
the shifted transcript and the cuts list, which is checked with the verifier's «Cortes» check.
Nothing is written to «2 Crudos» or «3 Editados».
"""
import json
import os
import subprocess
import sys
import tempfile
import traceback
from fractions import Fraction

import numpy as np

CUTTING_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, CUTTING_FOLDER)

import cutting_paths  # noqa: E402,F401
from checks import ERROR, OK, check_cuts, check_cuts_and_room, load_cuts_manifest  # noqa: E402
from cli_common import use_utf8_output  # noqa: E402
from clip_join import (ClipJoinError, ClipPiece, frame_boundaries, join_clips, merge_manifests,  # noqa: E402
                       probe_video)
from reel_contracts import (MANIFEST_PIECE_DURATION_KEY, MANIFEST_PIECES_KEY, MANIFEST_SEGMENTS_KEY,  # noqa: E402
                            MANIFEST_SOURCE_KEY, MANIFEST_TRANSCRIPTION_KEY, cut_times_in_video,
                            is_multi_source_manifest)
from thresholds import FFMPEG  # noqa: E402

use_utf8_output()

PROGRAM = os.path.join(CUTTING_FOLDER, "join_clips.py")
SIZE = (216, 384)
SAMPLE_RATE = 48000
VOICE_HZ = 220
# Each raw file: a «word» (tone) between 0.5 and 1.0 s; the cut clip is the [0.3, 1.3] segment of the raw file (1 s)
RAW_SECONDS = 2.0
WORD_SPAN = (0.5, 1.0)
SEGMENT = [0.3, 1.3]
CLIP_SECONDS = SEGMENT[1] - SEGMENT[0]


def _run(command):
    subprocess.run(command, check=True, capture_output=True)


def _make_raw(path, word_span=WORD_SPAN):
    """A «raw file»: a gray picture and the word sounding only in word_span (digital silence around it)."""
    start, end = word_span
    _run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s={SIZE[0]}x{SIZE[1]}:d={RAW_SECONDS}:r=30",
          "-f", "lavfi", "-i", f"sine=frequency={VOICE_HZ}:sample_rate={SAMPLE_RATE}:duration={RAW_SECONDS}",
          "-af", f"volume='if(between(t,{start},{end}),0.5,0)':eval=frame", "-map", "0:v", "-map", "1:a",
          "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-t", str(RAW_SECONDS), path])


def _make_clip(path, rate, source="testsrc2", tone=VOICE_HZ, seconds=CLIP_SECONDS):
    """A «cut» clip: a test picture at rate frames per second and a tone of the same length."""
    _run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"{source}=size={SIZE[0]}x{SIZE[1]}:rate={rate}",
          "-f", "lavfi", "-i", f"sine=frequency={tone}:sample_rate={SAMPLE_RATE}", "-t", f"{seconds:.4f}",
          "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path])


def _write(path, data):
    with open(path, "w", encoding="utf-8") as output_file:
        json.dump(data, output_file, ensure_ascii=False)


def _make_project(folder, rates=("60", "60000/1001"), same_raw=False):
    """Clips in «3 Editados/X», each from its raw file in «2 Crudos/X» (or all from the same one), with what cut.py
    leaves next to them."""
    raws = os.path.join(folder, "2 Crudos", "X")
    project = os.path.join(folder, "3 Editados", "X")
    os.makedirs(raws)
    os.makedirs(project)
    clips = []
    for number, rate in enumerate(rates, start=1):
        raw_name = "RAW_1" if same_raw else f"RAW_{number}"
        raw = os.path.join(raws, f"{raw_name}.MOV")
        if not os.path.exists(raw):
            _make_raw(raw)
            _write(os.path.join(project, f"{raw_name}.words.json"),
                   [{"word": f"palabra{number}", "start": WORD_SPAN[0], "end": WORD_SPAN[1], "conf": 0.95}])
        clip = os.path.join(project, f"CLIP_{number}_cut.mp4")
        _make_clip(clip, rate, tone=VOICE_HZ * number)
        _write(os.path.join(project, f"CLIP_{number}_cut.cuts.json"),
               {"fuente": f"../../2 Crudos/X/{raw_name}.MOV", "transcripcion_fuente": f"{raw_name}.words.json",
                "segmentos": [SEGMENT]})
        _write(os.path.join(project, f"CLIP_{number}_cut.words.json"),
               [{"word": f"clip{number}", "start": WORD_SPAN[0] - SEGMENT[0], "end": WORD_SPAN[1] - SEGMENT[0], "conf": 0.9}])
        clips.append(clip)
    return project, clips


def _frame_rgb(video, seconds):
    """The average color (R, G, B) of the frame at that second."""
    output = subprocess.run([FFMPEG, "-v", "error", "-ss", f"{seconds:.3f}", "-i", video, "-frames:v", "1",
                             "-vf", "scale=8:8", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            capture_output=True, check=True).stdout
    return np.frombuffer(output, np.uint8).reshape(-1, 3).mean(axis=0)


def _dominant_hz(video, start, end):
    """The strongest frequency of the sound between those two seconds."""
    output = subprocess.run([FFMPEG, "-v", "error", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", video,
                             "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    samples = np.frombuffer(output, np.float32)
    spectrum = np.abs(np.fft.rfft(samples))
    return float(np.fft.rfftfreq(len(samples), 1 / SAMPLE_RATE)[int(np.argmax(spectrum))])


def test_frame_boundaries_count_on_the_accumulated_time():
    assert frame_boundaries([1.0, 1.0], 60) == [0, 60, 120]
    clip_5994 = float(130 / Fraction(60000, 1001))   # IMG_5035_cut.mp4: 130 frames at 59.94
    assert frame_boundaries([clip_5994, 2.0], 60) == [0, 130, 250], frame_boundaries([clip_5994, 2.0], 60)


def _solid_clip(path, size, sar=1):
    _run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=white:s={size}:d=1:r=30",
          "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-vf", f"setsar={sar}",
          "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", path])


def _assert_white_region(video, seconds, expected):
    """Measure the source rectangle on the decoded frame, not the declared aspect ratio."""
    info = probe_video(video)
    pixels = subprocess.check_output([FFMPEG, "-v", "error", "-ss", str(seconds), "-i", video,
                                      "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"])
    frame = np.frombuffer(pixels, np.uint8).reshape(info.height, info.width)
    rows, columns = np.where(frame > 160)
    actual = (columns.min(), rows.min(), columns.max() + 1, rows.max() + 1)
    assert np.max(np.abs(np.subtract(actual, expected))) <= 2, (
        f"ERROR: rectángulo de la toma {actual} en lugar de {expected} a los {seconds} s. "
        "POR QUÉ: una imagen estirada deforma a la persona. CÓMO: revisá la escala y los márgenes "
        "en cutting/clip_join.py.")


def test_mixed_aspects_fit_the_first_clip_without_stretching_or_cropping():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder, rates=("30", "30"))
        _solid_clip(clips[1], "384x216")
        _solid_clip(clips[0], "216x384")
        for name, order, rectangle in (("portrait", clips, (0, 132, 216, 252)),
                                       ("landscape", clips[::-1], (132, 0, 252, 216))):
            path = os.path.join(project, name + ".mp4")
            join_clips([ClipPiece(clip) for clip in order], path)
            _assert_white_region(path, 1.5, rectangle)


def test_the_project_orientation_wins_even_with_a_different_first_clip():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder, rates=("30", "30"))
        _solid_clip(clips[0], "384x216")
        _solid_clip(clips[1], "216x384")
        path = os.path.join(project, "vertical.mp4")
        result = join_clips([ClipPiece(clip) for clip in clips], path, size=SIZE)
        info = probe_video(path)
        assert (info.width, info.height) == SIZE, (
            "ERROR: se usó el formato de la primera toma. POR QUÉ: un recorte posterior perdería los márgenes. "
            "CÓMO: uní hacia el formato elegido en cutting/clip_join.py.")
        _assert_white_region(path, 0.5, (0, 132, 216, 252))
        _assert_white_region(path, 1.5, (0, 0, 216, 384))
        with open(result.outputs["words"], encoding="utf-8") as transcript_file:
            transcript = json.load(transcript_file)
        assert info.frames == 60 and [word["start"] for word in transcript] == [0.2, 1.2], (
            "ERROR: se movió un subtítulo o un cuadro. POR QUÉ: el formato no debe alterar los tiempos. "
            "CÓMO: revisá las fronteras de cada clip en cutting/clip_join.py.")


def test_invalid_project_dimensions_are_refused_before_joining():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder, rates=("30", "30"))
        path = os.path.join(project, "invalid.mp4")
        for size in ((-1, 80), (31, 72), ("54", 96), (0, 0), (24,)):
            try:
                join_clips([ClipPiece(clip) for clip in clips], path, size=size)
            except ClipJoinError as error:
                assert error.usage and not os.path.exists(path), (
                    f"ERROR: salida parcial con tamaño {size}. POR QUÉ: debe fallar antes de codificar. "
                    "CÓMO: validá las dimensiones de cutting/clip_join.py.")
            else:
                raise AssertionError(f"ERROR: se aceptó el tamaño {size}. POR QUÉ: la composición necesita dos "
                                     "dimensiones pares positivas. CÓMO: validá size en cutting/clip_join.py.")


def test_same_aspect_does_not_enlarge_the_original_before_the_final_render():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder, rates=("30", "30"))
        path = os.path.join(project, "vertical.mp4")
        join_clips([ClipPiece(clip) for clip in clips], path, size=(432, 768))
        info = probe_video(path)
        assert (info.width, info.height) == SIZE, (
            "ERROR: se reescaló el corte sin motivo. POR QUÉ: duplica la conversión antes del render. "
            "CÓMO: mantené el tamaño si coincide el formato en cutting/clip_join.py.")


def test_camera_rotation_and_pixel_aspect_select_the_displayed_canvas():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder, rates=("30", "30"))
        landscape = os.path.join(project, "landscape.mp4")
        _solid_clip(landscape, "192x216", sar=2)
        _run([FFMPEG, "-v", "error", "-y", "-display_rotation", "90", "-i", landscape, "-c", "copy", clips[0]])
        _solid_clip(clips[1], "384x216")
        path = os.path.join(project, "rotated.mp4")
        join_clips([ClipPiece(clip) for clip in clips], path)
        info = probe_video(path)
        assert (info.width, info.height) == SIZE, (
            f"ERROR: la toma 16:9 girada quedó en {info.width}×{info.height}. POR QUÉ: pierde el formato visible. "
            "CÓMO: tené en cuenta el giro y la proporción de píxeles en cutting/clip_join.py.")
        _assert_white_region(path, 0.5, (0, 0, 216, 384))
        _assert_white_region(path, 1.5, (0, 132, 216, 252))


def test_swapped_footage_keeps_its_display_aspect_and_the_voice():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder, rates=("30", "30"))
        landscape = os.path.join(project, "swap.mp4")
        _solid_clip(landscape, "192x216", sar=2)
        path = os.path.join(project, "edited.mp4")
        join_clips([ClipPiece(clips[0], landscape), ClipPiece(clips[1])], path)
        _assert_white_region(path, 0.5, (0, 132, 216, 252))
        assert abs(_dominant_hz(path, 0.1, 0.9) - VOICE_HZ) < 5, (
            "ERROR: se sustituyó también la voz. POR QUÉ: se oye el video auxiliar. "
            "CÓMO: conservá el mapeo de audio original en cutting/clip_join.py.")

def test_joins_clips_of_different_raws_and_frame_rates_with_a_verifiable_cuts_list():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder)
        output = os.path.join(project, "x_cut.mp4")
        steps = []
        result = join_clips([ClipPiece(path) for path in clips], output, on_step=steps.append)
        assert steps[0] == "Revisando los clips" and len(steps) == 3, steps
        joined = probe_video(output)
        assert joined.fps == 60 and (joined.width, joined.height) == SIZE, joined
        clip_seconds = [probe_video(path).duration for path in clips]
        assert probe_video(clips[1]).fps == Fraction(60000, 1001)
        expected_frames = frame_boundaries(clip_seconds, 60)[-1]
        assert joined.frames == expected_frames, f"el de 59,94 también pasa a 60: {joined.frames} ≠ {expected_frames}"
        assert abs(result.duration - expected_frames / 60) < 1e-9 and result.verifiable
        # each piece's sound is its clip's, in place: it did not drift in the join
        assert abs(_dominant_hz(output, 0.1, 0.9) - VOICE_HZ) < 5 and abs(_dominant_hz(output, 1.1, 1.9) - 2 * VOICE_HZ) < 5
        with open(result.outputs["words"], encoding="utf-8") as words_file:
            words = json.load(words_file)
        assert [(word["word"], word["start"], word["end"]) for word in words] == [("clip1", 0.2, 0.7), ("clip2", 1.2, 1.7)]
        assert words[0]["conf"] == 0.9
        with open(result.outputs["txt"], encoding="utf-8") as text_file:
            assert text_file.read().strip() == "clip1 clip2"
        manifest = load_cuts_manifest(result.outputs["cuts"])
        assert is_multi_source_manifest(manifest), manifest
        first, second = manifest[MANIFEST_PIECES_KEY]
        assert first[MANIFEST_SOURCE_KEY] == "../../2 Crudos/X/RAW_1.MOV" and second[MANIFEST_TRANSCRIPTION_KEY] == "RAW_2.words.json"
        assert first[MANIFEST_SEGMENTS_KEY] == [SEGMENT] and first[MANIFEST_PIECE_DURATION_KEY] == 1.0
        assert abs(second[MANIFEST_PIECE_DURATION_KEY] - (expected_frames - 60) / 60) < 1e-6, "lo que ocupa en el video"
        assert cut_times_in_video(manifest) == [1.0], "la unión entre los clips es un corte"
        cuts = check_cuts(result.outputs["cuts"])
        assert cuts.status == OK and "2 piezas" in cuts.detail, cuts
        room = check_cuts_and_room(result.outputs["cuts"])[-1]
        assert "más ruidoso" in room.detail, room


def test_the_verifier_names_the_piece_and_the_second_of_a_cut_that_eats_a_word():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder)
        result = join_clips([ClipPiece(path) for path in clips], os.path.join(project, "x_cut.mp4"))
        manifest = load_cuts_manifest(result.outputs["cuts"])
        manifest[MANIFEST_PIECES_KEY][1][MANIFEST_SEGMENTS_KEY] = [[0.3, 0.8]]   # the second clip cuts inside the word
        broken = os.path.join(project, "broken.cuts.json")
        _write(broken, manifest)
        cuts = check_cuts(broken)
        assert cuts.status == ERROR and "pieza 2 («RAW_2.MOV»)" in cuts.detail and "segundo 1.50 del video" in cuts.detail, cuts
        assert "palabra2" in cuts.detail
        manifest[MANIFEST_PIECES_KEY][0].pop(MANIFEST_PIECE_DURATION_KEY)
        _write(broken, manifest)
        assert check_cuts(broken).status == ERROR and "duracion" in check_cuts(broken).detail


def test_a_piece_can_show_the_picture_of_an_hdr_take_with_the_voice_of_a_clip():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder, rates=("60", "60"))
        take = os.path.join(folder, "2 Crudos", "X", "TAKE.MOV")
        # A 3 s «iPhone HDR» take: red, without useful voice (a 1 kHz tone), tagged as HLG
        _run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=red:s={SIZE[0]}x{SIZE[1]}:d=3:r=60",
              "-f", "lavfi", "-i", "sine=frequency=1000:duration=3",
              "-vf", "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc",
              "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-color_primaries", "bt2020",
              "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc", "-c:a", "aac", take])
        assert probe_video(take).is_hdr
        result = join_clips([ClipPiece(clips[0]), ClipPiece(clips[1], take, None)], os.path.join(project, "x_cut.mp4"))
        red, green, blue = _frame_rgb(result.outputs["video"], 1.5)
        assert red > 100 and red > green + 40 and red > blue + 40, (red, green, blue)
        assert abs(_dominant_hz(result.outputs["video"], 1.1, 1.9) - 2 * VOICE_HZ) < 5, "la voz es la del clip, no la de la toma"
        swapped = result.pieces[1]
        assert swapped["imagen"] == take and swapped["hdr_a_sdr"] and abs(swapped["imagen_desde"] - 1.95) < 0.02, swapped
        manifest = load_cuts_manifest(result.outputs["cuts"])
        assert manifest[MANIFEST_PIECES_KEY][1][MANIFEST_SOURCE_KEY].endswith("RAW_2.MOV"), "la fuente es la de la voz"
        too_late = os.path.join(project, "y_cut.mp4")
        try:
            join_clips([ClipPiece(clips[0]), ClipPiece(clips[1], take, 2.5)], too_late)
            raise AssertionError("una imagen que no alcanza para la voz tiene que fallar")
        except ClipJoinError as error:
            assert error.usage and "no alcanza" in str(error), error
        assert not os.path.exists(too_late)


def test_the_picture_of_a_variable_frame_rate_take_is_measured_on_its_timestamps():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder, rates=("60", "60"))
        take = os.path.join(folder, "2 Crudos", "X", "TAKE_VFR.MOV")
        # A 3 s take with a variable frame rate, like an iPhone's: 1 s red at 60 and 2 s blue at 15, so 90 frames
        # with a 60 base rate (frames / r_frame_rate would say 1.5 s)
        _run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=red:s={SIZE[0]}x{SIZE[1]}:d=1:r=60",
              "-f", "lavfi", "-i", f"color=c=blue:s={SIZE[0]}x{SIZE[1]}:d=2:r=60",
              "-f", "lavfi", "-i", "sine=frequency=1000:duration=3",
              "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0,select='lt(t,1)+not(mod(n,4))'[v]",
              "-map", "[v]", "-map", "2:a", "-fps_mode", "vfr", "-c:v", "libx264", "-preset", "ultrafast",
              "-pix_fmt", "yuv420p", "-c:a", "aac", take])
        measured = probe_video(take)
        assert measured.fps == 60 and measured.frames == 90 and measured.playback_duration > 2.9, measured
        result = join_clips([ClipPiece(clips[0]), ClipPiece(clips[1], take, None)], os.path.join(project, "x_cut.mp4"))
        swapped = result.pieces[1]
        assert swapped["imagen_desde"] > 1.8, f"«final» es el último tramo de la toma: {swapped}"
        red, green, blue = _frame_rgb(result.outputs["video"], 1.5)
        assert blue > 100 and blue > red + 40, ("tiene que verse el tramo azul del final", red, green, blue)
        # A start that fits in the real 3 s is valid, even if frames / fps says the take is shorter
        later = join_clips([ClipPiece(clips[0]), ClipPiece(clips[1], take, 1.6)], os.path.join(project, "y_cut.mp4"))
        assert abs(later.pieces[1]["imagen_desde"] - 1.6) < 1e-6, later.pieces[1]


def test_clips_of_the_same_raw_keep_the_single_source_form():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder, rates=("30", "30"), same_raw=True)
        result = join_clips([ClipPiece(path) for path in clips], os.path.join(project, "x_cut.mp4"))
        manifest = load_cuts_manifest(result.outputs["cuts"])
        assert not is_multi_source_manifest(manifest) and manifest[MANIFEST_SEGMENTS_KEY] == [SEGMENT, SEGMENT], manifest
        assert check_cuts(result.outputs["cuts"]).status == OK


def test_clips_of_the_same_raw_a_frame_conversion_lengthens_keep_their_real_joins():
    # A real join stops before writing anything when the conversion would need frames a clip does not have, so the
    # list is checked where it is built: three 1 s clips of the same raw that take up 1, 1.5 and 1 s of the video
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder, rates=("30", "30", "30"), same_raw=True)
        lengths = (1.0, 1.5, 1.0)
        planned = [{"clip": probe_video(clip), "duration": length, "picture": None,
                    "manifest": (load_cuts_manifest(os.path.join(project, f"CLIP_{number}_cut.cuts.json")),
                                 os.path.join(project, f"CLIP_{number}_cut.cuts.json"))}
                   for number, (clip, length) in enumerate(zip(clips, lengths), start=1)]
        manifest, warnings = merge_manifests(planned, project, "x_cut.mp4")
        assert not warnings and is_multi_source_manifest(manifest), manifest
        joins = cut_times_in_video(manifest)
        assert len(joins) == 2 and abs(joins[0] - 1.0) < 1e-6 and abs(joins[1] - 2.5) < 1e-6, (joins, manifest)
        # Pieces as long as their segments still get the single-source form
        planned[1]["duration"] = CLIP_SECONDS
        manifest, _ = merge_manifests(planned, project, "x_cut.mp4")
        assert not is_multi_source_manifest(manifest) and manifest[MANIFEST_SEGMENTS_KEY] == [SEGMENT] * 3, manifest


def test_a_piece_shortened_by_the_frame_conversion_lists_the_cut_that_was_really_made():
    with tempfile.TemporaryDirectory() as folder:
        raws = os.path.join(folder, "2 Crudos", "X")
        project = os.path.join(folder, "3 Editados", "X")
        os.makedirs(raws)
        os.makedirs(project)
        clip_seconds = 86 / 60   # 86 frames at 60
        segment_end = round(SEGMENT[0] + clip_seconds, 4)
        # The word sounds until 1.725 s of the raw file: before the end of the clip's segment (1.7333)
        _make_raw(os.path.join(raws, "RAW_1.MOV"), word_span=(0.5, 1.725))
        _write(os.path.join(project, "RAW_1.words.json"), [{"word": "palabra", "start": 0.5, "end": 1.725, "conf": 0.95}])
        clip = os.path.join(project, "CLIP_1_cut.mp4")
        _make_clip(clip, "60", seconds=clip_seconds + 0.005)   # a hair longer, so ffmpeg keeps the 86th frame
        _write(os.path.join(project, "CLIP_1_cut.cuts.json"),
               {"fuente": "../../2 Crudos/X/RAW_1.MOV", "transcripcion_fuente": "RAW_1.words.json",
                "segmentos": [[SEGMENT[0], segment_end]]})
        _write(os.path.join(project, "CLIP_1_cut.words.json"), [{"word": "palabra", "start": 0.2, "end": 1.425}])
        # At 24 frames per second the 1.4333 s clip becomes a 34-frame piece (1.4167 s): its sound is trimmed one
        # 60th of a second earlier, inside the word, and the list has to say so
        result = join_clips([ClipPiece(clip)], os.path.join(project, "x_cut.mp4"), fps=Fraction(24))
        assert abs(result.duration - 34 / 24) < 1e-9, result.duration
        manifest = load_cuts_manifest(result.outputs["cuts"])
        (start, end), = manifest[MANIFEST_SEGMENTS_KEY]
        assert start == SEGMENT[0] and abs(end - (segment_end - (clip_seconds - 34 / 24))) < 2e-4, manifest
        assert abs((end - start) - result.duration) < 2e-4, "the segments last exactly what the piece lasts"
        cuts = check_cuts(result.outputs["cuts"])
        assert cuts.status == ERROR and "palabra" in cuts.detail, cuts


def test_the_join_never_overwrites_a_raw_file_or_its_transcript_not_even_with_force():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder)
        raw_words = os.path.join(project, "RAW_1.words.json")
        with open(raw_words, encoding="utf-8") as words_file:
            original = words_file.read()
        # RAW_1.mp4 would write RAW_1.words.json (the raw transcript); CLIP_2_cut.mp4, the clip and its transcript
        for output in (os.path.join(project, "RAW_1.mp4"), os.path.join(project, "CLIP_2_cut.mp4")):
            try:
                join_clips([ClipPiece(path) for path in clips], output, force=True)
                raise AssertionError(f"«{os.path.basename(output)}» pisaría una entrada: tiene que fallar")
            except ClipJoinError as error:
                assert error.usage and "ni con --force" in str(error), error
        with open(raw_words, encoding="utf-8") as words_file:
            assert words_file.read() == original, "the raw transcript was not touched"


def test_a_clip_without_its_cuts_list_or_transcript_is_refused():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder)
        os.remove(os.path.join(project, "CLIP_2_cut.words.json"))
        try:
            join_clips([ClipPiece(path) for path in clips], os.path.join(project, "x_cut.mp4"))
            raise AssertionError("sin transcripción tiene que fallar")
        except ClipJoinError as error:
            assert "transcripción" in str(error) and not error.usage, error
        assert not [name for name in os.listdir(project) if name.startswith(("x_cut", ".armando-"))]


def test_cli_writes_json_never_overwrites_without_force_and_checks_its_options():
    with tempfile.TemporaryDirectory() as folder:
        project, clips = _make_project(folder)
        output = os.path.join(project, "x_cut.mp4")
        environment = dict(os.environ, NO_COLOR="1")

        def run(*arguments):
            return subprocess.run([sys.executable, PROGRAM, *arguments], capture_output=True, text=True,
                                  encoding="utf-8", env=environment)

        done = run(*clips, "--output", output, "--fps", "30", "--json")
        assert done.returncode == 0, done.stderr
        document = json.loads(done.stdout)
        assert document["ok"] and document["cuadros_por_segundo"] == "30" and document["cortes_verificables"], document
        assert probe_video(output).frames == 60
        again = run(*clips, "--output", output, "--json")
        assert again.returncode == 2 and "--force" in json.loads(again.stdout)["error"]["message"]
        assert run(*clips, "--output", output, "--force").returncode == 0
        for bad in (["--picture", "3", clips[0]], ["--picture", "x", clips[0]], ["--picture", "1", clips[0], "ayer"],
                    ["--picture", "1"], ["--fps", "rápido"]):
            refused = run(*clips, "--output", os.path.join(project, "z.mp4"), *bad, "--json")
            assert refused.returncode == 2 and json.loads(refused.stdout)["error"]["code"] == "uso", (bad, refused.stdout)
        missing = run(*clips, "--no-input")
        assert missing.returncode == 2 and "--output" in missing.stderr, missing.stderr
        plain = run(*clips, "--output", os.path.join(project, "w.mp4"), "--no-input")
        assert plain.returncode == 0 and "\x1b[" not in plain.stderr and "[1/3]" in plain.stderr, plain.stderr


class Skipped(Exception):
    """The test does not apply on this computer (the reason goes in the message)."""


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
