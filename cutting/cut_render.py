"""Builds the cut video: the audio of each segment with fades and the video of each segment, frame by frame.

- **Audio:** it is read once (through the voice chain if requested), the segments are taken sample by sample, each edge
  gets a fade of FADE_SECONDS and they are joined. A repeated segment (a cold open) or one out of order costs no memory.
- **Video:** each segment is encoded on its own from its start (exact seek) with the exact number of frames, several at
  once, and they are joined without compressing again. Each segment stays in the kit's render cache: moving a cut only
  encodes that one. The frames of each segment are counted over the accumulated times of the cut, so the video never
  drifts from the audio, however many segments there are.
- **HDR → SDR:** if the raw take is HLG or PQ (iPhones), it goes to bt709 with a tonemap; otherwise its colors are kept.
- The frame rate is that of the raw take (up to 60): from 60 to the 25 of the reels the largest error is 6.7 ms, and
  from 30 it is twice that, with the same size and encoding time (measured with IMG_4554).

Everything is written to a temporary folder first; the video reaches its place only at the end, whole.
"""
import math
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import cutting_paths  # noqa: F401
import render_cache  # noqa: E402
import segments as kit_segments  # noqa: E402
from cut_settings import (AUDIO_BITRATE, AUDIO_CODEC, FADE_SECONDS, OUTPUT_PIXEL_FORMAT, SDR_COLOR_TAGS,  # noqa: E402
                          TEMPORARY_SUFFIX, TONEMAP_FILTER, VIDEO_CODEC, VIDEO_CRF, VIDEO_PRESET)
from cut_words import segment_offsets  # noqa: E402
from thresholds import FFMPEG  # noqa: E402

RAW_AUDIO_FORMAT = "f32le"
COLOR_TAG_OPTIONS = {"color_space": "-colorspace", "color_primaries": "-color_primaries",
                     "color_transfer": "-color_trc", "color_range": "-color_range"}
SDR_TAG_KEYS = {"colorspace": "color_space", "color_primaries": "color_primaries", "color_trc": "color_transfer",
                "color_range": "color_range"}
ERROR_PREVIEW_CHARACTERS = 400


class RenderError(RuntimeError):
    """ffmpeg no pudo armar el corte: el mensaje trae el paso y lo que dijo ffmpeg."""


def run_ffmpeg(arguments, step):
    result = subprocess.run([FFMPEG, "-v", "error", "-y", *arguments], capture_output=True)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()[-ERROR_PREVIEW_CHARACTERS:]
        raise RenderError(f"cut_render: ffmpeg falló en «{step}»: {detail}")
    return result.stdout


def read_audio(media, audio_filter=None):
    """El audio del crudo como float32 (muestras × canales), con audio_filter aplicado si hay (solo la pista de audio
    legible: la espacial de los iPhone no se toca)."""
    arguments = ["-i", media.path, "-map", f"0:{media.audio_index}", "-vn"]
    if audio_filter:
        arguments += ["-af", audio_filter]
    arguments += ["-ac", str(media.audio_channels), "-ar", str(media.audio_sample_rate), "-f", RAW_AUDIO_FORMAT, "-"]
    data = run_ffmpeg(arguments, "leer el audio")
    return np.frombuffer(data, np.float32).reshape(-1, media.audio_channels)


def cut_audio(samples, sample_rate, segments, fade_seconds=FADE_SECONDS):
    """Los tramos (segundos) tomados muestra por muestra, con un fundido lineal en cada borde, uno detrás del otro."""
    fade = max(1, int(round(fade_seconds * sample_rate)))
    pieces = []
    for start, end in segments:
        piece = samples[int(round(start * sample_rate)):int(round(end * sample_rate))].copy()
        ramp = np.linspace(0.0, 1.0, min(fade, len(piece)), dtype=np.float32)[:, None]
        # Preserve the attack if the first sample of the raw also opens the edit.
        if start != 0 or pieces:
            piece[:len(ramp)] *= ramp
        piece[len(piece) - len(ramp):] *= ramp[::-1]
        pieces.append(piece)
    return np.concatenate(pieces) if pieces else samples[:0]


def frame_counts(segments, frames_per_second):
    """Cuadros de cada tramo, contados sobre los tiempos acumulados del corte (el error nunca se acumula)."""
    offsets = segment_offsets(segments) + [sum(end - start for start, end in segments)]
    boundaries = [int(round(offset * frames_per_second)) for offset in offsets]
    return [later - earlier for earlier, later in zip(boundaries, boundaries[1:])]


def video_filter(media, start):
    steps = [TONEMAP_FILTER] if media.is_hdr else []
    # A camera track can start one or more frames after the soundtrack. At
    # source zero, hold its first frame until its original presentation time.
    fps = f"fps={media.frames_per_second}"
    if start == 0:
        fps += ":start_time=0"
    return ",".join(steps + [fps, f"format={OUTPUT_PIXEL_FORMAT}"])


def color_options(media):
    """Etiquetas de color de la salida: bt709 si se pasó de HDR a SDR; si no, las del crudo."""
    tags = {SDR_TAG_KEYS[key]: value for key, value in SDR_COLOR_TAGS.items()} if media.is_hdr else media.color_tags
    options = []
    for key, value in tags.items():
        options += [COLOR_TAG_OPTIONS[key], value]
    return options


def _encode_segment(media, start, frames, path):
    run_ffmpeg([*_segment_arguments(media, start, frames), str(path)], f"codificar el tramo desde {start:.2f} s")


def _segment_arguments(media, start, frames):
    # One keyframe per second: the render opens the cut at many points at once.
    return ["-ss", f"{start:.6f}", "-i", media.path, "-map", f"0:{media.video_index}", "-vf", video_filter(media, start),
            "-frames:v", str(frames), "-an", "-c:v", VIDEO_CODEC, "-crf", str(VIDEO_CRF), "-preset", VIDEO_PRESET,
            "-g", str(math.ceil(media.frames_per_second)), "-pix_fmt", OUTPUT_PIXEL_FORMAT, *color_options(media),
            "-f", "mp4"]


def _cached_segment(media, start, frames):
    """The encoded segment: the one of a previous cut if the raw take, the moment and the encoding are the same."""
    status = os.stat(media.path)
    name = render_cache.key(os.path.realpath(media.path), status.st_size, status.st_mtime_ns, FFMPEG,
                            *_segment_arguments(media, start, frames))
    path = render_cache.path("cut", name, ".mp4")
    if not render_cache.touch(path):
        render_cache.publish(path, lambda temporary: _encode_segment(media, start, frames, temporary))
    return path


def _encoded_segments(media, segments, on_segment):
    """The file of each segment, in order. Encodes several at once and reports them in order as they are ready."""
    counts = frame_counts(segments, float(media.frames_per_second))
    paths = []
    with ThreadPoolExecutor(kit_segments.default_workers()) as pool:
        pending = [pool.submit(_cached_segment, media, start, frames) for (start, _), frames in zip(segments, counts)]
        try:
            for encoded in pending:
                paths.append(encoded.result())
                if on_segment:
                    on_segment(len(paths), len(segments))
        finally:
            for encoded in pending:
                encoded.cancel()
    return paths


def render_cut(media, segments, output_path, audio=None, on_segment=None):
    """Escribe output_path con los tramos (segundos del crudo). on_segment(hechos, total) después de cada tramo.
    Lo escrito se mide después, con ffprobe (media_probe.stream_durations)."""
    work = tempfile.mkdtemp(prefix="slate_cut_")
    temporary_output = output_path + TEMPORARY_SUFFIX + os.path.splitext(output_path)[1]
    try:
        if audio is None and len(segments) == 1 and tuple(segments[0]) == (0.0, media.duration):
            # No edit point or cleanup: preserve the entire mix, without a fade on its last beat.
            audio = read_audio(media)[:round(media.duration * media.audio_sample_rate)]
        else:
            audio = cut_audio(read_audio(media) if audio is None else audio, media.audio_sample_rate, segments)
        audio_path = os.path.join(work, "audio.raw")
        audio.astype(np.float32).tofile(audio_path)
        listing = kit_segments.concat_list(_encoded_segments(media, segments, on_segment))
        list_path = os.path.join(work, "tramos.txt")
        with open(list_path, "w", encoding="utf-8") as list_file:
            list_file.write(listing)
        run_ffmpeg(["-f", "concat", "-safe", "0", "-i", list_path, "-f", RAW_AUDIO_FORMAT,
                     "-ar", str(media.audio_sample_rate), "-ac", str(media.audio_channels), "-i", audio_path,
                     "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", AUDIO_CODEC, "-b:a", AUDIO_BITRATE,
                     "-movflags", "+faststart", temporary_output], "juntar los tramos")
        os.replace(temporary_output, output_path)
        render_cache.prune()
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if os.path.exists(temporary_output):
            os.remove(temporary_output)
