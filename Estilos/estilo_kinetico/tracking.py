"""Seguimiento de la franja de los ojos cuadro a cuadro (template matching con numpy, sin OpenCV)."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from constants import CANVAS_WIDTH, TRACKING_SIZE
from video_io import FrameReader

TEMPLATE_HALF_WIDTH = 36
TEMPLATE_HALF_HEIGHT = 13
SEARCH_RADIUS = 10
CUT_SEARCH_RADIUS = 22
TEMPLATE_UPDATE_RATE = 0.08
SMOOTHING_WINDOW = 3


def _patch(frame, center_x, center_y):
    return frame[center_y - TEMPLATE_HALF_HEIGHT:center_y + TEMPLATE_HALF_HEIGHT,
                 center_x - TEMPLATE_HALF_WIDTH:center_x + TEMPLATE_HALF_WIDTH].astype(np.float32)


def _clamp_center(center_x, center_y, radius, shape):
    height, width = shape
    margin_x = TEMPLATE_HALF_WIDTH + radius
    margin_y = TEMPLATE_HALF_HEIGHT + radius
    return int(np.clip(center_x, margin_x, width - margin_x - 1)), int(np.clip(center_y, margin_y, height - margin_y - 1))


def _best_match(frame, template, center, radius):
    center_x, center_y = _clamp_center(center[0], center[1], radius, frame.shape)
    left = center_x - TEMPLATE_HALF_WIDTH - radius
    top = center_y - TEMPLATE_HALF_HEIGHT - radius
    region = frame[top:top + 2 * (TEMPLATE_HALF_HEIGHT + radius), left:left + 2 * (TEMPLATE_HALF_WIDTH + radius)]
    windows = sliding_window_view(region.astype(np.float32), template.shape)
    zero_mean_windows = windows - windows.mean(axis=(2, 3), keepdims=True)
    zero_mean_template = template - template.mean()
    distances = ((zero_mean_windows - zero_mean_template) ** 2).sum(axis=(2, 3))
    row, column = np.unravel_index(int(distances.argmin()), distances.shape)
    return left + column + TEMPLATE_HALF_WIDTH, top + row + TEMPLATE_HALF_HEIGHT


def _track(frames, start_index, start_center, indices, cut_frames):
    positions = {}
    template = _patch(frames[start_index], *start_center)
    center = start_center
    for index in indices:
        radius = CUT_SEARCH_RADIUS if index in cut_frames else SEARCH_RADIUS
        center = _best_match(frames[index], template, center, radius)
        template = (1 - TEMPLATE_UPDATE_RATE) * template + TEMPLATE_UPDATE_RATE * _patch(frames[index], *center)
        positions[index] = center
    return positions


def track_eye_band(video_path, fps, frame_count, start_time, start_center_source, cut_times):
    """Centro de la franja de los ojos en coordenadas del crudo (1080×1920) para cada cuadro."""
    scale = CANVAS_WIDTH / TRACKING_SIZE[0]
    reader = FrameReader(video_path, TRACKING_SIZE, fps, gray=True)
    frames = [reader.read().copy() for _ in range(frame_count)]
    reader.close()
    start_index = min(frame_count - 1, int(round(start_time * fps)))
    start_center = (int(round(start_center_source[0] / scale)), int(round(start_center_source[1] / scale)))
    cut_frames = {int(round(time * fps)) + offset for time in cut_times for offset in (0, 1)}
    positions = {start_index: start_center}
    positions.update(_track(frames, start_index, start_center, range(start_index + 1, frame_count), cut_frames))
    backward_cuts = {index - 1 for index in cut_frames}
    positions.update(_track(frames, start_index, start_center, range(start_index - 1, -1, -1), backward_cuts))
    track = np.array([positions[index] for index in range(frame_count)], dtype=np.float32) * scale
    return _smooth(track, cut_frames)


def _smooth(track, cut_frames):
    """Promedio corto para quitar temblor, sin mezclar posiciones de los dos lados de un corte."""
    smoothed = track.copy()
    half = SMOOTHING_WINDOW // 2
    for index in range(len(track)):
        neighbors = [index]
        for offset in range(1, half + 1):
            if index - offset >= 0 and not any(index - offset < cut <= index for cut in cut_frames):
                neighbors.append(index - offset)
            if index + offset < len(track) and not any(index < cut <= index + offset for cut in cut_frames):
                neighbors.append(index + offset)
        smoothed[index] = track[neighbors].mean(axis=0)
    return smoothed
