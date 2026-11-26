"""Limpieza del audio del corte: qué se hace (Cleanup) y el mismo camino para el corte y para el A/B.

Orden: el reductor de ruido (si hay) sobre todo el audio del crudo, alineado con el original; después bajar
respiraciones y el fondo de las pausas (quiet_pauses + pause_audio). Lo que Guido escucha en el A/B sale de acá, igual
que el corte.
"""
from dataclasses import dataclass

import cutting_paths  # noqa: F401
from cut_render import read_audio  # noqa: E402
from cut_settings import DEFAULT_BACKGROUND_DB  # noqa: E402
from denoisers import read_denoised  # noqa: E402
from pause_audio import apply_plan  # noqa: E402
from quiet_pauses import plan_pauses  # noqa: E402


@dataclass(frozen=True)
class Cleanup:
    """lower_breaths: bajar las respiraciones (S3, encendido por defecto). background_db: cuánto baja el fondo de las
    pausas. denoiser: un reductor de ruido de denoisers.DENOISERS. prefilter: un filtro de ffmpeg antes de todo (solo
    para comparar, como el filtro de graves que se descartó)."""
    lower_breaths: bool = True
    background_db: float = DEFAULT_BACKGROUND_DB
    denoiser: str = None
    prefilter: str = None

    def describe(self):
        parts = [part for part in (self.prefilter, self.denoiser) if part]
        if self.lower_breaths:
            parts.append("respiraciones bajadas")
        if self.background_db:
            parts.append(f"fondo de las pausas -{self.background_db:g} dB")
        return ", ".join(parts) or "tal cual"

    def as_dict(self):
        return {"bajar_respiraciones": self.lower_breaths, "bajar_fondo_db": self.background_db,
                "reductor_de_ruido": self.denoiser}

    @property
    def touches_audio(self):
        return self.lower_breaths or self.background_db > 0 or bool(self.denoiser or self.prefilter)


def plan_for(analysis, words, cleanup):
    """El plan de las pausas del crudo para esta limpieza (analysis: el del crudo original, 10 ms a 16 kHz)."""
    return plan_pauses(analysis, words, cleanup.background_db, cleanup.lower_breaths)


def clean_audio(media, plan, cleanup):
    """El audio del crudo entero ya limpio (muestras × canales, float32)."""
    audio = read_audio(media)
    if cleanup.denoiser or cleanup.prefilter:
        audio = read_denoised(media, cleanup.denoiser, plan, cleanup.prefilter, reference=audio)
    return apply_plan(audio, media.audio_sample_rate, plan)
