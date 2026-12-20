"""Lectura y escritura de cuadros con ffmpeg por pipe (sin archivos intermedios)."""
import os
import subprocess
import tempfile

import numpy as np

KIT_BIN = os.path.expanduser("~/ekia/bin")
FFMPEG = os.path.join(KIT_BIN, "ffmpeg.exe" if os.name == "nt" else "ffmpeg")
FFPROBE = os.path.join(KIT_BIN, "ffprobe.exe" if os.name == "nt" else "ffprobe")

# Al final del video, el filtro fps de ffmpeg puede dar uno o dos cuadros menos que duración × fps (redondea los
# tiempos distinto): esos se completan repitiendo el último. Si faltan más, el video se cortó antes de tiempo.
TRAILING_REPEAT_LIMIT = 2
ERROR_TAIL_CHARACTERS = 400
SDR_COLOR_SPACE = "bt709"
OUTPUT_PIXEL_FORMAT = "yuv420p"


class VideoReadError(RuntimeError):
    """ffmpeg no pudo dar los cuadros pedidos: el video está cortado, dañado o no existe."""


def probe_duration(path):
    """Duración en segundos de un video."""
    result = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                            capture_output=True, text=True)
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(f"video_io.probe_duration: ffprobe no pudo leer «{path}»: {result.stderr.strip()}")
    return float(result.stdout.strip())


def _frame_filters(size, fps, extra_filter):
    """fps, tamaño y filtros extra. Un video que no es vertical 9:16 se agranda hasta cubrir el cuadro y se recorta al
    centro (como reel.py del kit), en vez de estirarlo: un círculo de una grabación horizontal llegaba 3,16 veces más
    alto que ancho. Con un crudo vertical, el recorte no saca nada y el cuadro es el mismo de siempre."""
    width, height = size
    resize = f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=bicubic,crop={width}:{height}"
    return ",".join([f"fps={fps}", resize] + ([extra_filter] if extra_filter else []))


def read_frame_at(path, frame_index, size, fps, extra_filter=None):
    """Un solo cuadro (el número frame_index a fps cuadros por segundo), buscándolo directo con «-ss» antes de «-i»:
    no decodifica todo lo anterior. Da el mismo cuadro que FrameReader; con la viñeta de COLOR_GRADE_FILTER, el
    tramado puede diferir en 1 nivel de 255 (ffmpeg lo sortea cuadro a cuadro desde el primero que lee)."""
    width, height = size
    seconds = frame_index / fps
    result = subprocess.run([FFMPEG, "-v", "error", "-ss", f"{seconds:.6f}", "-i", path, "-vf",
                             _frame_filters(size, fps, extra_filter), "-frames:v", "1", "-f", "rawvideo",
                             "-pix_fmt", "rgb24", "-"], capture_output=True)
    if result.returncode != 0 or len(result.stdout) != width * height * 3:
        messages = result.stderr.decode("utf-8", errors="replace").strip()[-ERROR_TAIL_CHARACTERS:]
        raise VideoReadError(f"video_io.read_frame_at: ffmpeg no devolvió el cuadro {frame_index} ({seconds:.2f} s) de "
                             f"«{path}»: {messages or 'el video es más corto'}")
    return np.frombuffer(result.stdout, np.uint8).reshape(height, width, 3)


class FrameReader:
    """Lee los cuadros de un video en orden, ya escalados y con filtros opcionales.

    Si el video se termina antes de lo pedido, falla con VideoReadError en vez de repetir el último cuadro (salvo los
    TRAILING_REPEAT_LIMIT del final, que son redondeo). close() también falla si ffmpeg terminó con error después de
    haber llegado al final.
    """

    def __init__(self, path, size, fps, extra_filter=None, gray=False):
        width, height = size
        channels = 1 if gray else 3
        self.path = path
        self.fps = fps
        self.shape = (height, width) if gray else (height, width, channels)
        self.frame_bytes = width * height * channels
        self.last_frame = None
        self.frames_read = 0
        self.repeated_frames = 0
        self.reached_end = False
        # Los mensajes de ffmpeg van a un archivo temporal (no a un pipe, que podría llenarse y trabar la lectura):
        # se muestran solo si algo falla. Al cerrar el lector antes del final, ffmpeg se queja de «Broken pipe», que
        # acá es esperable y no se muestra.
        self._messages = tempfile.TemporaryFile()
        self.process = subprocess.Popen(
            [FFMPEG, "-v", "error", "-i", path, "-vf", _frame_filters(size, fps, extra_filter), "-f", "rawvideo",
             "-pix_fmt", "gray" if gray else "rgb24", "-"],
            stdout=subprocess.PIPE, stderr=self._messages)

    def _ffmpeg_messages(self):
        self._messages.seek(0)
        text = self._messages.read().decode("utf-8", errors="replace").strip()
        return text[-ERROR_TAIL_CHARACTERS:] if text else "sin mensajes de ffmpeg"

    def read(self):
        """Devuelve el próximo cuadro. Al terminar el video repite el último, como mucho TRAILING_REPEAT_LIMIT veces."""
        data = self.process.stdout.read(self.frame_bytes)
        if len(data) < self.frame_bytes:
            self.reached_end = True
            if self.last_frame is None:
                raise VideoReadError(f"video_io.FrameReader: no se pudo leer ningún cuadro de «{self.path}» "
                                     f"({self._ffmpeg_messages()})")
            self.repeated_frames += 1
            if self.repeated_frames > TRAILING_REPEAT_LIMIT:
                raise VideoReadError(
                    f"video_io.FrameReader: «{self.path}» se terminó en el cuadro {self.frames_read} "
                    f"({self.frames_read / self.fps:.2f} s) y se pidieron más: el video está cortado o dañado, o el plan "
                    f"dura más que el video. Mensajes de ffmpeg: {self._ffmpeg_messages()}")
            return self.last_frame
        self.frames_read += 1
        self.last_frame = np.frombuffer(data, np.uint8).reshape(self.shape)
        return self.last_frame

    def close(self):
        self.process.stdout.close()
        return_code = self.process.wait()
        try:
            if self.reached_end and return_code != 0:
                raise VideoReadError(f"video_io.FrameReader: ffmpeg terminó con código {return_code} al leer «{self.path}» "
                                     f"después de {self.frames_read} cuadros: {self._ffmpeg_messages()}")
        finally:
            self._messages.close()


class FrameEncodingError(RuntimeError):
    """Only failures of the output ffmpeg process are eligible for a codec retry."""


def output_filter(grain_strength):
    """Convert RGB to limited-range BT.709 before adding grain. Tags alone leave BT.601 samples."""
    return (f"scale=out_color_matrix={SDR_COLOR_SPACE}:out_range=tv,format={OUTPUT_PIXEL_FORMAT},"
            f"noise=alls={grain_strength}:allf=t,setparams=colorspace={SDR_COLOR_SPACE}:"
            f"color_primaries={SDR_COLOR_SPACE}:color_trc={SDR_COLOR_SPACE}")


class FrameWriter:
    """Encode composited RGB frames as SDR BT.709 H.264 with grain and normalized AAC audio."""

    def __init__(self, output_path, size, fps, audio_path, crf, grain_strength, audio_filter,
                 *, device_args=(), video_args=None):
        width, height = size
        self.output_path = output_path
        if video_args is None:
            video_args = ["-vf", output_filter(grain_strength), "-c:v", "libx264", "-crf", str(crf),
                          "-preset", "medium", "-pix_fmt", OUTPUT_PIXEL_FORMAT]
        self.process = subprocess.Popen(
            [FFMPEG, "-v", "error", "-y", *device_args, "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-i", audio_path, "-map", "0:v", "-map", "1:a",
             *video_args, "-af", audio_filter, "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
             "-movflags", "+faststart", output_path], stdin=subprocess.PIPE)

    def __enter__(self):
        return self

    def __exit__(self, error_type, error, traceback):
        try:
            self.close()
        except FrameEncodingError as close_error:
            if error is None:
                raise
            error.add_note(str(close_error))

    def write(self, frame):
        data = np.ascontiguousarray(frame, dtype=np.uint8).tobytes()
        try:
            self.process.stdin.write(data)
        except BrokenPipeError as error:
            raise FrameEncodingError(f"FFmpeg dejó de recibir cuadros para «{self.output_path}».") from error

    def close(self):
        try:
            self.process.stdin.close()
        except BrokenPipeError as error:
            raise FrameEncodingError(f"FFmpeg cerró el flujo de «{self.output_path}» antes de tiempo.") from error
        finally:
            status = self.process.wait()
        if status != 0:
            raise FrameEncodingError(f"FFmpeg terminó con código {status} al escribir «{self.output_path}».")
