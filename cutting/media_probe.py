"""Qué trae el crudo: duración, cuadros por segundo, si es HDR y cuál pista de audio se puede usar.

Los iPhone nuevos graban en HDR (HLG, 10 bits) y suman una pista de audio espacial (APAC) que ffmpeg no sabe leer:
ffprobe la muestra sin códec. Por eso se elige la primera pista de audio con códec conocido (la AAC) y nunca
«todas las pistas» (`-map 0:a`, que hace fallar a ffmpeg con esos archivos).
"""
import json
import subprocess
from dataclasses import dataclass
from fractions import Fraction

import cutting_paths  # noqa: F401
from cut_settings import DEFAULT_FRAMES_PER_SECOND, HDR_TRANSFERS  # noqa: E402
from thresholds import FFPROBE  # noqa: E402

MAX_FRAMES_PER_SECOND = 60
PROBE_ENTRIES = ("stream=index,codec_type,codec_name,r_frame_rate,color_transfer,color_space,color_primaries,"
                 "color_range,pix_fmt,channels,sample_rate:format=duration")


class MediaError(RuntimeError):
    """El crudo no se puede cortar (no se lee, no tiene video o no tiene un audio que ffmpeg sepa leer)."""


@dataclass(frozen=True)
class MediaInfo:
    path: str
    duration: float
    frames_per_second: Fraction
    video_index: int
    audio_index: int
    audio_channels: int
    audio_sample_rate: int
    color_transfer: str
    color_tags: dict

    @property
    def is_hdr(self):
        return self.color_transfer in HDR_TRANSFERS


def _frame_rate(text):
    try:
        rate = Fraction(text)
    except (ValueError, ZeroDivisionError):
        return Fraction(DEFAULT_FRAMES_PER_SECOND)
    if rate <= 0:
        return Fraction(DEFAULT_FRAMES_PER_SECOND)
    return min(rate, Fraction(MAX_FRAMES_PER_SECOND))


def parse_probe(path, data, require_video=True):
    """MediaInfo a partir del JSON de ffprobe. MediaError si falta un audio legible o, con require_video, el video
    (para escuchar un A/B alcanza con el audio)."""
    streams = data.get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video" and stream.get("codec_name")), None)
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio" and stream.get("codec_name")), None)
    if video is None and require_video:
        raise MediaError(f"«{path}» no tiene una pista de video que ffmpeg sepa leer")
    video = video or {}
    if audio is None:
        raise MediaError(f"«{path}» no tiene una pista de audio que ffmpeg sepa leer (sin audio no hay cortes que revisar)")
    tags = {key: video[key] for key in ("color_space", "color_primaries", "color_transfer", "color_range")
            if video.get(key) and video[key] != "unknown"}
    return MediaInfo(path, float(data.get("format", {}).get("duration", 0) or 0), _frame_rate(video.get("r_frame_rate", "")),
                     video.get("index"), int(audio["index"]), int(audio.get("channels") or 1),
                     int(audio.get("sample_rate") or 48000), video.get("color_transfer", ""), tags)


def stream_durations(path):
    """(segundos de video, segundos de audio) de un archivo ya escrito, medidos por ffprobe en cada pista."""
    result = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "json", path],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise MediaError(f"ffprobe no pudo leer «{path}»: {result.stderr.strip()[:300]}")
    durations = {}
    for stream in json.loads(result.stdout or "{}").get("streams", []):
        if stream.get("codec_type") in ("video", "audio") and stream.get("duration"):
            durations.setdefault(stream["codec_type"], float(stream["duration"]))
    return durations.get("video", 0.0), durations.get("audio", 0.0)


def probe(path, require_video=True):
    result = subprocess.run([FFPROBE, "-v", "error", "-show_entries", PROBE_ENTRIES, "-of", "json", path],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise MediaError(f"ffprobe no pudo leer «{path}»: {result.stderr.strip()[:300]}")
    return parse_probe(path, json.loads(result.stdout or "{}"), require_video)
