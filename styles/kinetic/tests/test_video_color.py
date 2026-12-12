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


if __name__ == "__main__":
    unittest.main()
