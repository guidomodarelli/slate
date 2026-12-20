"""Check the encoded colors, signaling and soundtrack of the kinetic compositor."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from constants import FRAMES_PER_SECOND, GRAIN_STRENGTH  # noqa: E402
from video_io import FFMPEG, FFPROBE, FrameWriter  # noqa: E402

COLORS = np.array([(210, 50, 40), (255, 211, 20), (75, 190, 60), (32, 66, 193), (211, 172, 139),
                   (128, 128, 128), (0, 0, 0), (255, 255, 255)])
PATCH_SIZE = 64


def diagnosis(problem, consequence):
    return (f"ERROR: {problem}. POR QUÉ: {consequence}. "
            "CÓMO: revisá FrameWriter en styles/kinetic/video_io.py y repetí styles/kinetic/tests/test_video_color.py.")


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
        writer = FrameWriter(cls.video, (frame.shape[1], frame.shape[0]), FRAMES_PER_SECOND,
                             sound, crf=0, grain_strength=GRAIN_STRENGTH, audio_filter="anull")
        try:
            for _ in range(FRAMES_PER_SECOND):
                writer.write(frame)
        finally:
            writer.close()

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


def test_invalid_codec_reaps_process_and_keeps_drawing_error(tmp_path):
    import pytest
    from video_io import FrameEncodingError

    sound = tmp_path / "tone.wav"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", sound], check=True)
    for drawing_error in (False, True):
        with pytest.raises(ValueError if drawing_error else FrameEncodingError):
            with FrameWriter(tmp_path / "invalid.mp4", (64, 64), FRAMES_PER_SECOND, sound, 18,
                             GRAIN_STRENGTH, "anull", video_args=["-c:v", "invalid-encoder"]) as writer:
                if drawing_error:
                    raise ValueError("El plano no entra en el cuadro.")
                writer.write(np.zeros((64, 64, 3), np.uint8))
        assert writer.process.returncode != 0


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

    def encode(device_args, video_args, destination):
        with FrameWriter(destination, CANVAS_SIZE, FRAMES_PER_SECOND, source, VIDEO_CRF, GRAIN_STRENGTH,
                         "anull", device_args=device_args, video_args=video_args) as writer:
            for index in range(frame_count):
                writer.write(np.full((*CANVAS_SIZE[::-1], 3), index * 50, np.uint8))

    assert _export_video(plan, frame_count, encode) == "libx264"
    video, audio = json.loads(subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_streams", "-of", "json", output]))["streams"]
    assert (video["color_space"], video["color_range"], audio["codec_name"]) == ("bt709", "tv", "aac")
    assert int(video["nb_frames"]) == frame_count


def test_redraw_after_encoder_failure_has_one_face_per_frame(tmp_path):
    import pytest
    import time
    from constants import FACE_SOURCE_POINT
    from framing import Framing, FramingTimeline
    from render import ReelPlan, _draw_attempt
    from scenes import TalkingScene
    from video_io import FrameEncodingError

    source = tmp_path / "source.mp4"
    output = tmp_path / "video.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=1",
                    "-f", "lavfi", "-i", "sine=duration=1", source], check=True)
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    plan = ReelPlan(str(source), str(output), [TalkingScene(0, 1, timeline)], [], timeline,
                    (0, FACE_SOURCE_POINT), defocus_intro=False)
    eyes = [FACE_SOURCE_POINT] * 3
    args = (plan, len(eyes), eyes, source, "anull", 1, None, time.time(), [])
    with pytest.raises(FrameEncodingError):
        _draw_attempt(*args, ["-c:v", "invalid-encoder"], tmp_path / "failed.mp4")
    recorder = _draw_attempt(*args, None, output)
    face = next(item for item in recorder.as_dict(len(eyes))["elements"] if item["id"] == "face")
    assert [box[0] for box in face["boxes"]] == list(range(len(eyes)))
    assert [point[0] for point in face["eyes"]] == list(range(len(eyes)))


if __name__ == "__main__":
    unittest.main()
