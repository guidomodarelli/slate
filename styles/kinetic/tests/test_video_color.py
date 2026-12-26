"""Check the encoded colors, signaling and soundtrack of the kinetic compositor."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kinetic_paths  # noqa: E402,F401
from constants import FRAMES_PER_SECOND, GRAIN_STRENGTH  # noqa: E402
from video_io import FFMPEG, FFPROBE, output_filter  # noqa: E402
import color_painters  # noqa: E402
import segments  # noqa: E402
import video_encoder  # noqa: E402

COLORS = np.array([(210, 50, 40), (255, 211, 20), (75, 190, 60), (32, 66, 193), (211, 172, 139),
                   (128, 128, 128), (0, 0, 0), (255, 255, 255)])
PATCH_SIZE = 64


def diagnosis(problem, consequence):
    return (f"ERROR: {problem}. POR QUÉ: {consequence}. "
            "CÓMO: revisá output_filter en styles/kinetic/video_io.py y repetí styles/kinetic/tests/test_video_color.py.")


def encode(paint, job, size, frame_count, sound, output, crf, *, video_args=None):
    """The same path as the render: segments drawn, encoded with the grain of the style and joined with the sound."""
    take = Path(output).with_suffix(".take.mp4")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=s={size[0]}x{size[1]}:r={FRAMES_PER_SECOND}:d=2",
                    take], check=True)
    if video_args is None:
        video_args = video_encoder.CPU.arguments(0, crf, output_filter(GRAIN_STRENGTH))[1]
    segments.render(lambda first, stop: job, paint, segments.Source(str(take), "", size, FRAMES_PER_SECOND), frame_count,
                    audio_inputs=["-i", str(sound)],
                    audio_args=["-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"],
                    output=str(output), device_args=[], video_args=video_args, code=[Path(__file__).parent], workers=1)


class VideoColorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.video = Path(folder.name) / "chart.mp4"
        sound = Path(folder.name) / "tone.wav"
        subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", sound], check=True)
        frame = np.repeat(COLORS[None, :, :], PATCH_SIZE, axis=0).repeat(PATCH_SIZE, axis=1)
        # Lossless encoding keeps the subtle temporal grain measurable on flat patches.
        encode(color_painters.patches, {"chart": frame.tolist()}, (frame.shape[1], frame.shape[0]), FRAMES_PER_SECOND,
               sound, cls.video, 0)

    def test_sdr_stream_signals_limited_bt709(self):
        probe = subprocess.check_output([FFPROBE, "-v", "error", "-show_streams", "-of", "json", self.video])
        video, audio = json.loads(probe)["streams"]
        tags = tuple(video.get(key) for key in ("color_space", "color_primaries", "color_transfer", "color_range"))
        self.assertEqual(tags, ("bt709", "bt709", "bt709", "tv"),
                         diagnosis(f"el MP4 declara {tags}", "cada reproductor puede interpretar los colores distinto"))
        self.assertEqual((video["codec_name"], video["pix_fmt"], audio["codec_name"], audio["sample_rate"]),
                         ("h264", "yuv420p", "aac", "48000"),
                         diagnosis("cambió el formato de exportación", "el reproductor necesita video y audio compatibles"))

    def test_decoded_bt709_colors_match_the_rgb_composite(self):
        # Read the pixels as a BT.709 player would, independently of the stream's metadata.
        data = subprocess.check_output([FFMPEG, "-v", "error", "-i", self.video, "-vf",
                                        "scale=in_color_matrix=bt709:in_range=tv,format=rgb24", "-f", "rawvideo", "-"])
        frames = np.frombuffer(data, np.uint8).reshape(-1, PATCH_SIZE, len(COLORS), PATCH_SIZE, 3)
        self.assertEqual(len(frames), FRAMES_PER_SECOND,
                         diagnosis("se perdió parte del segundo de video", "la imagen debe durar lo mismo que el tono"))
        interior = frames[:, :, :, 8:-8, :]
        deviation = np.abs(interior.mean(axis=(0, 1, 3)) - COLORS).max()
        self.assertLessEqual(deviation, 4, diagnosis(f"desvío RGB de {deviation:.1f} niveles sobre 255",
                                                   "la matriz de salida altera el color del montaje"))
        self.assertTrue(np.any(interior[1:] != interior[:-1]),
                        diagnosis("los cuadros quedaron idénticos", "se perdió el grano temporal del estilo"))

    def test_tone_stays_aligned_for_the_full_second(self):
        data = subprocess.check_output([FFMPEG, "-v", "error", "-i", self.video, "-map", "0:a:0", "-f", "f32le", "-"])
        samples = np.frombuffer(data, "<f4")[:48000]
        self.assertEqual(len(samples), 48000, diagnosis("se cortó el audio", "la última sílaba podría perderse"))
        tone = np.sin(2 * np.pi * 440 * np.arange(len(samples)) / 48000)
        self.assertGreater(np.corrcoef(samples, tone)[0, 1], 0.99,
                           diagnosis("la pista cambió o quedó desfasada", "el sonido no sigue la imagen"))


def test_an_encoder_failure_can_be_retried_and_a_drawing_error_cannot(tmp_path):
    import pytest

    sound = tmp_path / "tone.wav"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", sound], check=True)
    job = {"shape": (64, 64)}
    for paint, codec, error in ((color_painters.fail, None, ValueError),
                                (color_painters.grays, ["-c:v", "invalid-encoder"], video_encoder.EncodingError)):
        with pytest.raises(error):
            encode(paint, job, (64, 64), 4, sound, tmp_path / "invalid.mp4", 18, video_args=codec)
        assert not (tmp_path / "invalid.mp4").exists()


def test_export_preserves_previous_video_on_drawing_failure(tmp_path, monkeypatch):
    import pytest
    from render import ReelPlan, _export_video

    monkeypatch.setenv("EKIA_VIDEO_ENCODER", "cpu")
    source = tmp_path / "source.mp4"
    output = tmp_path / "video.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=1", source], check=True)
    plan = ReelPlan(str(source), str(output), [], [], None, (0, (0, 0)))
    previous = source.read_bytes()
    output.write_bytes(previous)
    attempts = []

    def abort(device_args, video_args, destination):
        attempts.append(destination)
        Path(destination).write_bytes(b"partial")
        raise ValueError("El plano no entra en el cuadro.")

    with pytest.raises(ValueError, match="plano"):
        _export_video(plan, FRAMES_PER_SECOND, abort)
    assert len(attempts) == 1
    assert output.read_bytes() == previous
    assert not Path(attempts[0]).exists()


def test_a_failed_render_leaves_nothing_next_to_the_reel(tmp_path, monkeypatch):
    import pytest
    import render

    from constants import FACE_SOURCE_POINT
    from framing import Framing, FramingTimeline
    from scenes import TalkingScene
    from tracking import write_eye_track

    monkeypatch.setenv("EKIA_VIDEO_ENCODER", "cpu")
    monkeypatch.setenv("KINETIC_WORKERS", "1")
    source = tmp_path / "source.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=1",
                    "-f", "lavfi", "-i", "sine=duration=1", source], check=True)
    eyes = tmp_path / "source.eyes.json"
    write_eye_track(str(eyes), [FACE_SOURCE_POINT] * FRAMES_PER_SECOND, FRAMES_PER_SECOND, "Prueba sintética")
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    # Block the final rename with a real directory. The audio mix and encoding must still clean up.
    output = tmp_path / "video.mp4"
    output.mkdir()
    plan = render.ReelPlan(str(source), str(output), [TalkingScene(0, 1, timeline)], [], timeline,
                           (0, FACE_SOURCE_POINT), eye_track_path=str(eyes), eye_span_px=120, defocus_intro=False)
    with pytest.raises(OSError) as failure:
        render.render(plan)
    assert failure.value.filename2 == str(output), failure.value
    assert output.is_dir() and not list(output.iterdir()), output
    left = sorted(path.name for path in tmp_path.iterdir())
    assert left == ["source.eyes.json", "source.mp4", "video.mp4"], (
        f"ERROR: quedaron archivos de un render que falló: {left}. POR QUÉ: se confunden con los del reel y ocupan lugar. "
        "CÓMO: armá la mezcla en la carpeta temporal de render() en styles/kinetic/render.py.")


def test_export_cpu_preserves_real_audio_and_color(tmp_path, monkeypatch):
    from constants import CANVAS_SIZE, VIDEO_CRF
    from render import ReelPlan, _export_video

    monkeypatch.setenv("EKIA_VIDEO_ENCODER", "cpu")
    source = tmp_path / "source.mp4"
    output = tmp_path / "video.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=1",
                    "-f", "lavfi", "-i", "sine=duration=1", source], check=True)
    plan = ReelPlan(str(source), str(output), [], [], None, (0, (0, 0)))
    frame_count = 4

    def draw(device_args, video_args, destination):
        encode(color_painters.grays, {"shape": CANVAS_SIZE[::-1]}, CANVAS_SIZE, frame_count, source, destination, VIDEO_CRF,
               video_args=video_args)

    assert _export_video(plan, frame_count, draw) == "libx264"
    video, audio = json.loads(subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_streams", "-of", "json", output]))["streams"]
    assert (video["color_space"], video["color_range"], audio["codec_name"]) == ("bt709", "tv", "aac")
    assert int(video["nb_frames"]) == frame_count


def test_redraw_after_encoder_failure_has_one_face_per_frame(tmp_path):
    import pytest
    from constants import FACE_SOURCE_POINT
    from framing import Framing, FramingTimeline
    from render import ReelPlan, _draw_attempt
    from scenes import TalkingScene

    source = tmp_path / "source.mp4"
    output = tmp_path / "video.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=1",
                    "-f", "lavfi", "-i", "sine=duration=1", source], check=True)
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    plan = ReelPlan(str(source), str(output), [TalkingScene(0, 1, timeline)], [], timeline,
                    (0, FACE_SOURCE_POINT), defocus_intro=False)
    eyes = [FACE_SOURCE_POINT] * 3
    args = (plan, len(eyes), eyes, str(source), "anull", 1, [])
    with pytest.raises(video_encoder.EncodingError):
        _draw_attempt(*args, ["-c:v", "invalid-encoder"], str(tmp_path / "failed.mp4"))
    recorder = _draw_attempt(*args, video_encoder.CPU.arguments(0, 18, output_filter(GRAIN_STRENGTH))[1], str(output))
    face = next(item for item in recorder.as_dict(len(eyes))["elements"] if item["id"] == "face")
    assert [box[0] for box in face["boxes"]] == list(range(len(eyes)))
    assert [point[0] for point in face["eyes"]] == list(range(len(eyes)))


if __name__ == "__main__":
    unittest.main()
