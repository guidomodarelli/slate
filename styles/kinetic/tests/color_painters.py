"""Pintores para test_video_color.py: los procesos del render los importan por su nombre."""
import cv2
import numpy as np


def patches(job, indexes, frames, emit):
    """Cada cuadro es la misma carta de colores."""
    chart = cv2.cvtColor(np.asarray(job["chart"], np.uint8), cv2.COLOR_RGB2RGBA)
    for _ in zip(indexes, frames, strict=True):
        emit(chart)


def grays(job, indexes, frames, emit):
    """Un gris distinto por cuadro."""
    for index, _ in zip(indexes, frames, strict=True):
        emit(np.full((*job["shape"], 4), index * 50, np.uint8))


def fail(job, indexes, frames, emit):
    raise ValueError("El plano no entra en el cuadro.")
