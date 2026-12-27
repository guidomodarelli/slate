"""What is measured by looking at the video: the pixelates and the rests. The engine does not record them in the layout (the plan
requests them), so they are measured in the image, and this works for any reel."""
import json
import subprocess
import threading
from fractions import Fraction
from itertools import count

import numpy as np

from thresholds import FFMPEG, FFPROBE

from .constants import (DYNAMIC_REST_MIN_SECONDS, PIXELATE_ANALYSIS_SIZE, PIXELATE_IGNORED_START_SECONDS, PIXELATE_MAX_RATIO,
                        PIXELATE_NEIGHBOR_FRAMES, PIXELATE_RECOVERED_MIN_RATIO, PIXELATE_RECOVERY_FRAMES,
                        REST_ANALYSIS_FPS, REST_ANALYSIS_SIZE, REST_MAX_MOVING_SHARE, REST_MIN_SECONDS,
                        REST_PIXEL_CHANGE)
from .edge_motion import EdgeMotion
from .graphic_motion import GraphicMotion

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


def _measure_frames(video_path, size, measure, fps=None, *, color=False):
    """[measure(frame)] for each frame (gray or RGB, downscaled to `size`, `fps` per second if given), or None if ffmpeg could
    not read the video. Streams one frame at a time so memory does not grow with the video length."""
    width, height = size
    shape = (height, width, 3) if color else (height, width)
    pixel_format = "rgb24" if color else "gray"
    frame_bytes = width * height * (3 if color else 1)
    sampling = f"fps={fps}," if fps else ""
    command = [FFMPEG, "-v", "error", "-i", video_path, "-vf",
               f"{sampling}scale={width}:{height}:flags=area,format={pixel_format}", "-f", "rawvideo", "-"]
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
            measured.append(measure(np.frombuffer(raw, np.uint8).reshape(shape).astype(np.float32)))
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


def edge_energy_per_frame(video_path, *, observe=None):
    """Share one video decode between transition detection and the optional Blender edge check."""
    def measure(frame):
        if observe is not None:
            observe(next(indices), frame)
        return float(np.abs(np.diff(frame, axis=1)).mean())

    indices = count()
    energies = _measure_frames(video_path, PIXELATE_ANALYSIS_SIZE, measure)
    return None if energies is None else np.array(energies)


def rests_from_moving_shares(shares, fps, *, dynamic=False):
    """The (from, to) stretches of at least REST_MIN_SECONDS where the image is still. shares[i] is how much of the frame
    changes between samples i and i + 1."""
    rests, start = [], None
    for index, share in enumerate([*shares, 1.0]):
        still = share < REST_MAX_MOVING_SHARE
        if still and start is None:
            start = index
        elif not still and start is not None:
            if (index - start) / fps >= (DYNAMIC_REST_MIN_SECONDS if dynamic else REST_MIN_SECONDS):
                rests.append((start / fps, index / fps))
            start = None
    return rests


def measure_rests(video_path, *, dynamic=False):
    """The rests of the video, or None if it could not be read."""
    previous = []

    def moving_share(frame):
        share = float((np.abs(frame - previous[0]) > REST_PIXEL_CHANGE).mean()) if previous else None
        previous[:] = [frame]
        return share

    shares = _measure_frames(video_path, REST_ANALYSIS_SIZE, moving_share, REST_ANALYSIS_FPS)
    return None if shares is None else rests_from_moving_shares(shares[1:], REST_ANALYSIS_FPS, dynamic=dynamic)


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


def measure_motion(video_path, fps, blender, elements, size):
    """Measure actual exits for the same Blender shots logged on the exported timeline."""
    shots = {index: name for name, frames in blender.items() for index in frames}
    borders = EdgeMotion()
    movement = GraphicMotion(elements, size, shots, fps)

    def inspect(index, frame):
        borders.observe(index, frame, shots.get(index))
        movement.observe(index, frame, shots.get(index))

    energy = edge_energy_per_frame(video_path, observe=inspect if shots or movement.subjects else None)
    if energy is None:
        return None, None if shots else (), None
    return pixelate_times_from_energy(energy, fps), borders.intervals(fps), movement.intervals()


def measure_pixelates(video_path, fps):
    """Seconds with a pixelate in the video, or None if it could not be read."""
    return measure_motion(video_path, fps, {}, (), PIXELATE_ANALYSIS_SIZE)[0]


def measure_recurring_background(video_path, elements, fps):
    """Return intervals with matching outer bands, or None when the MP4 cannot be measured."""
    from .constants import (BACKGROUND_CHANNEL_TOLERANCE, BACKGROUND_FPS, BACKGROUND_MIN_OCCURRENCES,
                            BACKGROUND_MIN_SHARE, BACKGROUND_SAMPLE_SIZE, BACKGROUND_SIZE_TOLERANCE,
                            MIN_ILLUSTRATION_SIDE_PX)
    from .measures import illustrations_of, face_widths

    faces = face_widths(elements)
    spans = []
    for item in illustrations_of(elements):
        start, end = item.seconds(fps)
        if item.longest_side < MIN_ILLUSTRATION_SIDE_PX or end - start < 2 / BACKGROUND_FPS:
            continue
        if (item.first_frame + item.last_frame) // 2 in faces:
            continue
        dimensions = np.array([item.peak_width, item.peak_height])
        if spans and start < spans[-1][1]:
            first, last, previous = spans[-1]
            spans[-1] = (first, max(last, end), np.maximum(previous, dimensions))
        else:
            spans.append((start, end, dimensions))
    if len(spans) < BACKGROUND_MIN_OCCURRENCES:
        return ()

    def margins(frame):
        return np.stack([band.mean(axis=(0, 1)) for band in
                         (frame[:, :4], frame[:, -4:], frame[:8], frame[-8:])])

    samples = _measure_frames(video_path, BACKGROUND_SAMPLE_SIZE, margins, BACKGROUND_FPS, color=True)
    if not samples or spans[-1][1] > (len(samples) + 1) / BACKGROUND_FPS:
        return None
    groups = []
    for start, end, dimensions in spans:
        region = samples[round(start * BACKGROUND_FPS):round(end * BACKGROUND_FPS)]
        if not region:
            return None
        signature = np.median(region, axis=0)
        for reference, size, matches in groups:
            # A blurred take can legitimately tie different compositions together.
            comparable = np.all(np.abs(size - dimensions) <= BACKGROUND_SIZE_TOLERANCE * size)
            if comparable and np.max(np.abs(reference - signature)) <= BACKGROUND_CHANNEL_TOLERANCE:
                matches.append((start, end))
                break
        else:
            groups.append((signature, dimensions, [(start, end)]))
    repeated = max((matches for _, _, matches in groups), key=len)
    return tuple(repeated) if len(repeated) >= max(BACKGROUND_MIN_OCCURRENCES, len(spans) * BACKGROUND_MIN_SHARE) else ()
