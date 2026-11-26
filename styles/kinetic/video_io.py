"""Lectura y escritura de cuadros con ffmpeg por pipe (sin archivos intermedios)."""
import os
import subprocess

import numpy as np

KIT_BIN = os.path.expanduser("~/editar-con-ia/bin")
FFMPEG = os.path.join(KIT_BIN, "ffmpeg.exe" if os.name == "nt" else "ffmpeg")
FFPROBE = os.path.join(KIT_BIN, "ffprobe.exe" if os.name == "nt" else "ffprobe")


def probe_duration(path):
    """Duración en segundos de un video."""
    result = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                            capture_output=True, text=True)
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(f"video_io.probe_duration: ffprobe no pudo leer «{path}»: {result.stderr.strip()}")
    return float(result.stdout.strip())


class FrameReader:
    """Lee los cuadros de un video en orden, ya escalados y con filtros opcionales."""

    def __init__(self, path, size, fps, extra_filter=None, gray=False):
        width, height = size
        filters = [f"fps={fps}", f"scale={width}:{height}:flags=bicubic"]
        if extra_filter:
            filters.append(extra_filter)
        channels = 1 if gray else 3
        self.path = path
        self.shape = (height, width) if gray else (height, width, channels)
        self.frame_bytes = width * height * channels
        self.last_frame = None
        # «fatal»: al cerrar el lector antes del final, ffmpeg se queja de «Broken pipe», que acá es esperable.
        self.process = subprocess.Popen(
            [FFMPEG, "-v", "fatal", "-i", path, "-vf", ",".join(filters), "-f", "rawvideo",
             "-pix_fmt", "gray" if gray else "rgb24", "-"],
            stdout=subprocess.PIPE)

    def read(self):
        """Devuelve el próximo cuadro. Al terminar el video repite el último (los tiempos redondean distinto)."""
        data = self.process.stdout.read(self.frame_bytes)
        if len(data) < self.frame_bytes:
            if self.last_frame is None:
                raise RuntimeError(f"video_io.FrameReader: no se pudo leer ningún cuadro de «{self.path}»")
            return self.last_frame
        self.last_frame = np.frombuffer(data, np.uint8).reshape(self.shape)
        return self.last_frame

    def close(self):
        self.process.stdout.close()
        self.process.wait()


class FrameWriter:
    """Escribe cuadros RGB a un mp4 (H.264 + AAC) con grano de película sutil y el volumen normalizado."""

    def __init__(self, output_path, size, fps, audio_path, crf, grain_strength, audio_filter):
        width, height = size
        self.output_path = output_path
        self.process = subprocess.Popen(
            [FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
             "-r", str(fps), "-i", "-", "-i", audio_path, "-map", "0:v", "-map", "1:a",
             "-vf", f"format=yuv420p,noise=alls={grain_strength}:allf=t", "-af", audio_filter,
             "-c:v", "libx264", "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", output_path],
            stdin=subprocess.PIPE)

    def write(self, frame):
        self.process.stdin.write(np.ascontiguousarray(frame, dtype=np.uint8).tobytes())

    def close(self):
        self.process.stdin.close()
        if self.process.wait() != 0:
            raise RuntimeError(f"video_io.FrameWriter: ffmpeg falló al escribir «{self.output_path}»")
