"""Lo que se mide mirando el video: los pixelados. El motor no los anota en el layout (los pide el plan), así que se
miden en la imagen, y vale para cualquier reel."""
import subprocess

import numpy as np

from thresholds import FFMPEG

from .constants import (PIXELATE_ANALYSIS_SIZE, PIXELATE_IGNORED_START_SECONDS, PIXELATE_MAX_RATIO,
                        PIXELATE_NEIGHBOR_FRAMES, PIXELATE_RECOVERED_MIN_RATIO, PIXELATE_RECOVERY_FRAMES)

DECODE_TIMEOUT_SECONDS = 180


def edge_energy_per_frame(video_path):
    """Energía de los bordes horizontales de cada cuadro (gris, reducido), o None si ffmpeg no pudo leer el video."""
    width, height = PIXELATE_ANALYSIS_SIZE
    command = [FFMPEG, "-v", "error", "-i", video_path, "-vf", f"scale={width}:{height}:flags=area,format=gray",
               "-f", "rawvideo", "-"]
    try:
        raw = subprocess.run(command, capture_output=True, timeout=DECODE_TIMEOUT_SECONDS, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    count = len(raw) // (width * height)
    if count == 0:
        return None
    frames = np.frombuffer(raw[:count * width * height], np.uint8).reshape(count, height, width).astype(np.float32)
    return np.abs(np.diff(frames, axis=2)).mean(axis=(1, 2))


def pixelate_times_from_energy(energy, fps):
    """Segundos de cada pixelado: un cuadro cuya energía cae por debajo de PIXELATE_MAX_RATIO de la de sus vecinos y que
    vuelve a la normalidad a los PIXELATE_RECOVERY_FRAMES cuadros (un cambio de escena no vuelve)."""
    count = len(energy)
    times, last_frame = [], -PIXELATE_RECOVERY_FRAMES * 2
    for index in range(count):
        if index / fps < PIXELATE_IGNORED_START_SECONDS:
            continue
        around = energy[max(0, index - PIXELATE_NEIGHBOR_FRAMES):index + PIXELATE_NEIGHBOR_FRAMES + 1]
        typical = float(np.median(around))
        if typical <= 0 or energy[index] / typical >= PIXELATE_MAX_RATIO:
            continue
        sides = [energy[position] / typical for position in (index - PIXELATE_RECOVERY_FRAMES, index + PIXELATE_RECOVERY_FRAMES)
                 if 0 <= position < count]
        if sides and min(sides) < PIXELATE_RECOVERED_MIN_RATIO:
            continue
        if index - last_frame <= PIXELATE_RECOVERY_FRAMES:
            continue
        times.append(round(index / fps, 3))
        last_frame = index
    return times


def measure_pixelates(video_path, fps):
    """Segundos con pixelado en el video, o None si no se pudo leer."""
    energy = edge_energy_per_frame(video_path)
    return None if energy is None else pixelate_times_from_energy(energy, fps)
