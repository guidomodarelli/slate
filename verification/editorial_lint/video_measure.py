"""What is measured by looking at the video: the pixelates. The engine does not record them in the layout (the plan
requests them), so they are measured in the image, and this works for any reel."""
import subprocess
import threading

import numpy as np

from thresholds import FFMPEG

from .constants import (PIXELATE_ANALYSIS_SIZE, PIXELATE_IGNORED_START_SECONDS, PIXELATE_MAX_RATIO,
                        PIXELATE_NEIGHBOR_FRAMES, PIXELATE_RECOVERED_MIN_RATIO, PIXELATE_RECOVERY_FRAMES)

DECODE_TIMEOUT_SECONDS = 180


def _read_exactly(stream, size):
    """Reads exactly `size` bytes completing partial reads; returns fewer only at end of stream."""
    chunks, remaining = [], size
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def edge_energy_per_frame(video_path):
    """Horizontal edge energy of each frame (gray, downscaled), or None if ffmpeg could not read the video.
    Streams one frame at a time so memory does not grow with the video length."""
    width, height = PIXELATE_ANALYSIS_SIZE
    frame_bytes = width * height
    command = [FFMPEG, "-v", "error", "-i", video_path, "-vf", f"scale={width}:{height}:flags=area,format=gray",
               "-f", "rawvideo", "-"]
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    timed_out = threading.Event()

    def kill_on_timeout():
        timed_out.set()
        process.kill()

    watchdog = threading.Timer(DECODE_TIMEOUT_SECONDS, kill_on_timeout)
    watchdog.start()
    energies = []
    try:
        while True:
            raw = _read_exactly(process.stdout, frame_bytes)
            if len(raw) < frame_bytes:
                break
            frame = np.frombuffer(raw, np.uint8).reshape(height, width).astype(np.float32)
            energies.append(float(np.abs(np.diff(frame, axis=1)).mean()))
    except (OSError, ValueError):
        return None
    finally:
        watchdog.cancel()
        if process.poll() is None:
            process.kill()
        process.stdout.close()
        process.wait()
    if timed_out.is_set() or (process.returncode != 0 and not energies):
        return None
    return np.array(energies) if energies else None


def pixelate_times_from_energy(energy, fps):
    """Seconds of each pixelate: a frame whose energy falls below PIXELATE_MAX_RATIO of its neighbors' and that returns to
    normal after PIXELATE_RECOVERY_FRAMES frames (a scene change does not return)."""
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
    """Seconds with a pixelate in the video, or None if it could not be read."""
    energy = edge_energy_per_frame(video_path)
    return None if energy is None else pixelate_times_from_energy(energy, fps)
