"""Volumen de los reels en dos pasadas (M25): medir y después aplicar una sola ganancia fija.

Antes el reel se normalizaba con loudnorm de una pasada (LOUDNORM_FILTER), que no sabe cuánto suena el audio entero y
va subiendo y bajando la ganancia mientras suena: se oye como bombeo y no siempre llega a -14 (el corte de #4 quedaba
en -15,4 LUFS). Ahora:

  1. Se mide el audio con loudnorm (LOUDNORM_MEASURE_FILTER, que imprime un JSON con lo medido). Se mide a 192 kHz y
     en el modo lineal de loudnorm sin ganancia: en su modo dinámico mide de menos en los audios cortos (ver
     reel_contracts.py).
  2. Se aplica loudnorm con lo medido y linear=true (reel_contracts.loudnorm_linear_filter): una ganancia fija para
     todo el reel, que lo deja en -14 LUFS, sin bombeo.

loudnorm solo usa el modo lineal si los picos entran: el pico real (true peak) más la ganancia no puede pasar el techo
(LOUDNORM_TRUE_PEAK_DBTP, -1,5 dBTP). La voz de Guido tiene picos muy por encima de su volumen medio (en #4, 22,6 dB:
el corte suena a -36,8 LUFS con picos de -14,2 dBTP), así que subirla 22,8 dB pasaría el techo por mucho y loudnorm
volvería en silencio al modo dinámico. En ese caso se pone antes un limitador de picos (alimiter, con la ganancia
adelante y el techo LIMITER_MARGIN_DB por debajo del de loudnorm, para lo que suben los picos entre muestras) y se
vuelve a medir: la segunda pasada aplica la ganancia lineal sobre el audio ya limitado. Si el limitador baja un poco
el volumen, o los picos entre muestras pasan el techo, se corrige y se mide otra vez (hasta MAX_LIMITER_ROUNDS).

El contrato (el objetivo, el techo, los filtros) está en reel_contracts.py; acá solo se corre ffmpeg. Lo usan el motor
(styles/kinetic/render.py), la unión de piezas (cutting/piece_join.py) y el A/B de la voz (cutting/voice_ab.py). El
verificador mide el resultado aparte (checks.measure_loudness) y lo acepta con su tolerancia.
"""
import json
import math
import re
import subprocess
from dataclasses import dataclass

from reel_contracts import (LOUDNORM_FILTER, LOUDNORM_JSON_KEYS, LOUDNORM_JSON_MODE_KEY, LOUDNORM_MAX_RANGE_LU,
                            LOUDNORM_MEASURE_FILTER, LOUDNORM_SAMPLE_RATE, LOUDNORM_TRUE_PEAK_DBTP,
                            REEL_AUDIO_SAMPLE_RATE, TARGET_LOUDNESS_LUFS, loudnorm_linear_filter)
from thresholds import FFMPEG, LOUDNESS_TOLERANCE_LU

LIMITER_MARGIN_DB = 1.0        # el limitador deja los picos 1 dB debajo del techo: lo que suben entre muestras
# La ganancia y el limitador corren a la frecuencia a la que se mide el pico real (LOUDNORM_SAMPLE_RATE, 192 kHz): si
# no, ffmpeg elige la frecuencia de la cadena según lo que pide el filtro que sigue, y el limitador limitaba distinto al
# medir y al aplicar (con el gancho 1 de #4, picos de -1,0 dBTP en vez de -2,5). A 192 kHz ve también los picos entre
# muestras. Después se vuelve a la del reel (REEL_AUDIO_SAMPLE_RATE) antes de medir: lo que el limitador agrega arriba
# de 24 kHz no llega al reel, y medido a 192 kHz contaba (un audio de prueba con mucho ruido agudo quedaba en -14,2).
LIMITER_ATTACK_MS = 5          # lo que mira adelante el limitador (latency=true lo compensa: no corre el audio)
LIMITER_RELEASE_MS = 50
MIN_LIMITER_CEILING_DB = -24.0   # el techo más bajo que acepta alimiter (limit=0,0625)
MAX_LIMITER_ROUNDS = 6        # con la voz de #4 alcanzan dos; un audio que se limita casi entero (prueba) pide cinco
MIN_LOUDNESS_SLOPE = 0.1      # cuánto sube el volumen por cada dB de ganancia, como mínimo, al estimar la próxima
LIMITER_CORRECTION_DB = 0.1    # un poco más de lo justo al corregir el techo, para no quedar en el borde
# loudnorm no usa el modo lineal si lo medido es uno de estos valores (los que da sin audio suficiente)
UNMEASURED_TRUE_PEAK = 99.0
UNMEASURED_THRESHOLD = -70.0
JSON_BLOCK_PATTERN = re.compile(r"\{[^{}]*\}", re.S)
ERROR_TAIL_CHARACTERS = 600
MODE_LINEAR = "lineal"
MODE_LIMITED = "lineal con limitador de picos"
MODE_ONE_PASS = "una pasada (dinámico)"


class LoudnessError(RuntimeError):
    """ffmpeg no pudo medir el volumen del audio: el mensaje dice qué se midió y qué contestó ffmpeg."""


@dataclass(frozen=True)
class LoudnessMeasurement:
    """Lo que midió loudnorm (en LUFS, dBTP y LU), con los nombres de su JSON."""
    input_i: float
    input_tp: float
    input_lra: float
    input_thresh: float
    target_offset: float
    normalization_type: str = ""

    @property
    def is_finite(self):
        return all(math.isfinite(value) for value in (self.input_i, self.input_tp, self.input_lra, self.input_thresh))

    @property
    def gain_db(self):
        """La ganancia que lo deja en el objetivo."""
        return TARGET_LOUDNESS_LUFS - self.input_i

    @property
    def peak_after_gain_db(self):
        """El pico real que tendría con esa ganancia."""
        return self.input_tp + self.gain_db

    def fits_linear(self):
        """Si la segunda pasada puede ser una ganancia fija: la condición de loudnorm para su modo lineal (af_loudnorm.c
        de ffmpeg), salvo la del rango cero, que se resuelve con volume (linear_filter)."""
        return (self.is_finite and self.input_tp != UNMEASURED_TRUE_PEAK and self.input_thresh != UNMEASURED_THRESHOLD
                and self.input_i != 0 and self.input_lra <= LOUDNORM_MAX_RANGE_LU
                and self.peak_after_gain_db <= LOUDNORM_TRUE_PEAK_DBTP)

    def linear_filter(self):
        """La segunda pasada: loudnorm lineal con lo medido (reel_contracts.loudnorm_linear_filter). Con un sonido que
        no cambia nada de volumen (rango 0, un tono parejo), loudnorm no acepta el modo lineal: ahí va la misma ganancia
        con volume."""
        if self.input_lra == 0:
            return f"volume={self.gain_db:.2f}dB:precision=float"
        return loudnorm_linear_filter(self.input_i, self.input_tp, self.input_lra, self.input_thresh, self.target_offset)


@dataclass(frozen=True)
class LoudnessPlan:
    """El filtro de audio que deja el reel en -14 LUFS y lo que se midió para armarlo.

    audio_filter va tal cual en «-af» (o en un grafo de filtros); measured es el audio de entrada; limited_db, cuánto
    baja los picos el limitador (0 si no hizo falta); mode, MODE_LINEAR, MODE_LIMITED o MODE_ONE_PASS (no se pudo
    medir, o los picos no entraron ni con el limitador)."""
    audio_filter: str
    measured: LoudnessMeasurement
    mode: str
    limited_db: float = 0.0
    rounds: int = 1

    def describe(self):
        """Una línea para la persona: de cuánto a cuánto y cómo."""
        if not self.measured.is_finite:
            return "no se pudo medir el volumen (¿audio en silencio?): se normalizó en una pasada"
        detail = f"{self.measured.input_i:.1f} → {TARGET_LOUDNESS_LUFS:g} LUFS"
        if self.mode == MODE_LIMITED:
            return f"{detail}, con una ganancia fija y un limitador que baja {self.limited_db:.1f} dB los picos"
        if self.mode == MODE_LINEAR:
            return f"{detail}, con una ganancia fija ({self.measured.gain_db:+.1f} dB)"
        return f"{detail} en una pasada (los picos no entraron ni con el limitador: puede bombear)"


def parse_loudnorm_json(messages, where):
    """El JSON que loudnorm imprime al final (el último bloque {…} de los mensajes de ffmpeg) como LoudnessMeasurement."""
    blocks = JSON_BLOCK_PATTERN.findall(messages)
    for block in reversed(blocks):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        if all(key in data for key in LOUDNORM_JSON_KEYS):
            values = [float(data[key]) for key in LOUDNORM_JSON_KEYS]   # «-inf» con audio en silencio
            return LoudnessMeasurement(*values, normalization_type=str(data.get(LOUDNORM_JSON_MODE_KEY, "")))
    raise LoudnessError(f"loudness_normalization: loudnorm no devolvió lo medido al medir {where} "
                        f"({messages.strip()[-ERROR_TAIL_CHARACTERS:] or 'sin mensajes de ffmpeg'})")


def run_measurement(command, where):
    """Corre un ffmpeg que termina en LOUDNORM_MEASURE_FILTER (salida a null) y devuelve lo medido."""
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise LoudnessError(f"loudness_normalization: ffmpeg falló (código {result.returncode}) al medir {where}: "
                            f"{result.stderr.strip()[-ERROR_TAIL_CHARACTERS:]}")
    return parse_loudnorm_json(result.stderr, where)


def input_measurer(input_arguments, where, ffmpeg=FFMPEG):
    """Una función measure(cadena) para plan_normalization que mide el audio de input_arguments (por ejemplo
    ["-i", "mezcla.wav"]) pasado por cadena, una lista de filtros de ffmpeg separados por comas."""
    def measure(chain):
        return run_measurement([ffmpeg, "-hide_banner", "-nostats", *input_arguments, "-vn", "-af", chain,
                                "-f", "null", "-"], where)
    return measure


def limiter_prefix(gain_db, ceiling_db, output_rate=REEL_AUDIO_SAMPLE_RATE):
    """La ganancia y el limitador de picos que van antes de la segunda pasada: sube gain_db (en coma flotante, sin
    recortar) y no deja pasar nada sobre ceiling_db dBFS, a LOUDNORM_SAMPLE_RATE (así ve también los picos entre las
    muestras de 48 kHz y las dos pasadas procesan lo mismo) y vuelve a output_rate. latency=true compensa lo que mira
    adelante el limitador, así el audio no se corre respecto del video; level=false no le cambia el volumen por su
    cuenta."""
    limit = 10 ** (max(MIN_LIMITER_CEILING_DB, ceiling_db) / 20)
    return (f"aresample={LOUDNORM_SAMPLE_RATE},volume={gain_db:.2f}dB:precision=float,alimiter=limit={limit:.5f}"
            f":attack={LIMITER_ATTACK_MS:g}"
            f":release={LIMITER_RELEASE_MS:g}:level=false:latency=true,aresample={output_rate}")


def playback_filter(normalization, lift_db=0.0):
    """Apply a requested listening lift after normalization, with headroom for AAC encoding."""
    if not 0 <= lift_db <= LOUDNESS_TOLERANCE_LU - LIMITER_MARGIN_DB:
        raise ValueError("Volumen de escucha fuera del margen del verificador. Revisá la ganancia de la mezcla.")
    if not lift_db:
        return normalization.audio_filter
    return f"{normalization.audio_filter},{limiter_prefix(lift_db, LOUDNORM_TRUE_PEAK_DBTP - LIMITER_MARGIN_DB)}"


def plan_normalization(measure):
    """El filtro que deja el audio en -14 LUFS con una ganancia fija (LoudnessPlan).

    measure(cadena) mide el audio pasado por cadena (filtros de ffmpeg separados por comas; siempre termina en
    LOUDNORM_MEASURE_FILTER) y devuelve un LoudnessMeasurement: input_measurer arma una para un archivo, y la unión de
    piezas, una para su grafo de filtros. Se mide una vez y, si los picos no entran, una vez más por cada ronda del
    limitador (lo normal es una)."""
    measured = measure(LOUDNORM_MEASURE_FILTER)
    if not measured.is_finite:
        return LoudnessPlan(LOUDNORM_FILTER, measured, MODE_ONE_PASS)
    if measured.fits_linear():
        return LoudnessPlan(measured.linear_filter(), measured, MODE_LINEAR)
    gain_db = measured.gain_db
    ceiling_db = LOUDNORM_TRUE_PEAK_DBTP - LIMITER_MARGIN_DB
    prefix, slope, previous = limiter_prefix(gain_db, ceiling_db), 1.0, None
    for round_number in range(1, MAX_LIMITER_ROUNDS + 1):
        prefix = limiter_prefix(gain_db, ceiling_db)
        limited = measure(f"{prefix},{LOUDNORM_MEASURE_FILTER}")
        if limited.fits_linear():
            return LoudnessPlan(f"{prefix},{limited.linear_filter()}", measured, MODE_LIMITED,
                                limited_db=measured.input_tp + gain_db - ceiling_db, rounds=round_number + 1)
        if not limited.is_finite:
            break
        # No entró: el limitador bajó el volumen (falta ganancia adelante) o los picos entre muestras pasan el techo.
        # Lo que suben los picos sobre el techo se le resta al techo, y la ganancia de adelante sube lo que falta según
        # cuánto subió el volumen la última vez por cada dB (con mucho limitador, menos de 1): en la ronda siguiente la
        # segunda pasada casi no tiene que subir nada.
        if previous is not None and gain_db != previous[0]:
            slope = max(MIN_LOUDNESS_SLOPE, (limited.input_i - previous[1]) / (gain_db - previous[0]))
        previous = (gain_db, limited.input_i)
        overshoot_db = limited.input_tp - ceiling_db
        ceiling_db = min(ceiling_db, LOUDNORM_TRUE_PEAK_DBTP - max(0.0, overshoot_db) - LIMITER_CORRECTION_DB)
        gain_db += limited.gain_db / slope
    return LoudnessPlan(f"{prefix},{LOUDNORM_FILTER}", measured, MODE_ONE_PASS, rounds=MAX_LIMITER_ROUNDS + 1)


def normalization_for_input(input_arguments, where, ffmpeg=FFMPEG):
    """plan_normalization para el audio de input_arguments (por ejemplo ["-i", "mezcla.wav"])."""
    return plan_normalization(input_measurer(input_arguments, where, ffmpeg))
