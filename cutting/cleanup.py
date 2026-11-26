"""Limpieza del audio del corte: qué se hace (Cleanup) y el camino que sigue el corte.

Hoy: bajar las respiraciones de las pausas (quiet_pauses + pause_audio), encendido por defecto.
"""
from dataclasses import dataclass

import cutting_paths  # noqa: F401
from cut_render import read_audio  # noqa: E402
from pause_audio import apply_plan  # noqa: E402
from quiet_pauses import plan_pauses  # noqa: E402


@dataclass(frozen=True)
class Cleanup:
    """lower_breaths: bajar las respiraciones (S3, encendido por defecto)."""
    lower_breaths: bool = True

    def describe(self):
        return "respiraciones bajadas" if self.lower_breaths else "tal cual"

    def as_dict(self):
        return {"bajar_respiraciones": self.lower_breaths}

    @property
    def touches_audio(self):
        return self.lower_breaths


def plan_for(analysis, words, cleanup):
    """El plan de las pausas del crudo para esta limpieza (analysis: el del crudo original, 10 ms a 16 kHz)."""
    return plan_pauses(analysis, words, lower_breaths=cleanup.lower_breaths)


def clean_audio(media, plan, cleanup):
    """El audio del crudo entero ya limpio (muestras × canales, float32)."""
    return apply_plan(read_audio(media), media.audio_sample_rate, plan)
