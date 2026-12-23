"""Painters for test_video_color.py: the render processes import them by name."""
import cv2
import numpy as np


def patches(job, indexes, frames, emit):
    """Every frame is the same color chart."""
    chart = cv2.cvtColor(np.asarray(job["chart"], np.uint8), cv2.COLOR_RGB2RGBA)
    for _ in zip(indexes, frames, strict=True):
        emit(chart)


def grays(job, indexes, frames, emit):
    """A different gray in each frame."""
    for index, _ in zip(indexes, frames, strict=True):
        emit(np.full((*job["shape"], 4), index * 50, np.uint8))


def fail(job, indexes, frames, emit):
    raise ValueError("El plano no entra en el cuadro.")
