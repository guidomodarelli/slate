"""What is measured by looking at the video: the pixelates and the rests. The engine does not record them in the layout (the plan
requests them), so they are measured in the image, and this works for any reel."""
import json
import subprocess
import threading
from fractions import Fraction

import numpy as np

from thresholds import FFMPEG, FFPROBE

from .constants import (PIXELATE_ANALYSIS_SIZE, PIXELATE_IGNORED_START_SECONDS, PIXELATE_MAX_RATIO,
                        PIXELATE_NEIGHBOR_FRAMES, PIXELATE_RECOVERED_MIN_RATIO, PIXELATE_RECOVERY_FRAMES,
                        REST_ANALYSIS_FPS, REST_ANALYSIS_SIZE, REST_MAX_MOVING_SHARE, REST_MIN_SECONDS,
                        REST_PIXEL_CHANGE)

DECODE_TIMEOUT_SECONDS = 180
PROBE_TIMEOUT_SECONDS = 30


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


def _measure_gray_frames(video_path, size, measure, fps=None):
    """[measure(frame)] for each frame (gray, downscaled to `size`, `fps` per second if given), or None if ffmpeg could
    not read the video. Streams one frame at a time so memory does not grow with the video length."""
    width, height = size
    frame_bytes = width * height
    sampling = f"fps={fps}," if fps else ""
    command = [FFMPEG, "-v", "error", "-i", video_path, "-vf",
               f"{sampling}scale={width}:{height}:flags=area,format=gray", "-f", "rawvideo", "-"]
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
    measured = []
    try:
        while True:
            raw = _read_exactly(process.stdout, frame_bytes)
            if len(raw) < frame_bytes:
                break
            measured.append(measure(np.frombuffer(raw, np.uint8).reshape(height, width).astype(np.float32)))
    except (OSError, ValueError):
        return None
    finally:
        watchdog.cancel()
        if process.poll() is None:
            process.kill()
        process.stdout.close()
        process.wait()
    if timed_out.is_set() or (process.returncode != 0 and not measured):
        return None
    return measured or None


def edge_energy_per_frame(video_path):
    """Horizontal edge energy of each frame, or None if the video could not be read."""
    energies = _measure_gray_frames(video_path, PIXELATE_ANALYSIS_SIZE,
                                    lambda frame: float(np.abs(np.diff(frame, axis=1)).mean()))
    return None if energies is None else np.array(energies)


def rests_from_moving_shares(shares, fps):
    """The (from, to) stretches of at least REST_MIN_SECONDS where the image is still. shares[i] is how much of the frame
    changes between samples i and i + 1."""
    rests, start = [], None
    for index, share in enumerate([*shares, 1.0]):
        still = share < REST_MAX_MOVING_SHARE
        if still and start is None:
            start = index
        elif not still and start is not None:
            if (index - start) / fps >= REST_MIN_SECONDS:
                rests.append((start / fps, index / fps))
            start = None
    return rests


def measure_rests(video_path):
    """The rests of the video, or None if it could not be read."""
    previous = []

    def moving_share(frame):
        share = float((np.abs(frame - previous[0]) > REST_PIXEL_CHANGE).mean()) if previous else None
        previous[:] = [frame]
        return share

    shares = _measure_gray_frames(video_path, REST_ANALYSIS_SIZE, moving_share, REST_ANALYSIS_FPS)
    return None if shares is None else rests_from_moving_shares(shares[1:], REST_ANALYSIS_FPS)


def video_timing(video_path):
    """(seconds, frames per second, (width, height)) of the video, or None if it could not be read."""
    command = [FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height,r_frame_rate:format=duration", "-of", "json", video_path]
    try:
        data = json.loads(subprocess.run(command, capture_output=True, text=True, timeout=PROBE_TIMEOUT_SECONDS).stdout)
        stream = data["streams"][0]
        return float(data["format"]["duration"]), float(Fraction(stream["r_frame_rate"])), (stream["width"], stream["height"])
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, IndexError, ZeroDivisionError):
        return None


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
