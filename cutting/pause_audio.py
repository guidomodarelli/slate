"""Aplica el plan de las pausas (quiet_pauses.py) al audio: baja las respiraciones y, si se pidió, el fondo.

- **Respiraciones:** se bajan por frecuencia, solo donde sobran: cada frecuencia de la respiración queda al nivel que
  tiene el ruido de la habitación en las pausas. Una respiración suena casi toda arriba de 1 kHz (+11 a +24 dB sobre la
  habitación en IMG_4554) y apenas abajo de 500 Hz (+0 a +5 dB): bajar todo parejo dejaría un agujero en el zumbido de
  la habitación (EXEN6302) o casi no la bajaría (su volumen total está apenas 1 a 7 dB sobre la habitación). Así queda
  el mismo fondo que en el resto de la pausa, nunca silencio digital.
- **Fondo de las pausas:** baja parejo, con los fundidos del plan.

Las respiraciones se procesan con una STFT local (ventana de Hann al 75 %): fuera de ellas la ganancia es 1 y el audio
sale igual que entró.
"""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

import cutting_paths  # noqa: F401
from cut_settings import (BREATH_ROOM_HEADROOM_DB, BREATH_SPECTRUM_SMOOTHING_HZ, BREATH_TIME_SMOOTHING_FRAMES,  # noqa: E402
                          MIN_ROOM_FRAMES,
                          PAUSE_FADE_SECONDS, STFT_SECONDS)
from thresholds import ENERGY_WINDOW_SECONDS  # noqa: E402

POWER_EPSILON = 1e-20
OVERLAP_FACTOR = 4


def frame_size(sample_rate):
    """Potencia de 2 más cercana a STFT_SECONDS (1024 muestras a 48 kHz)."""
    return int(2 ** round(np.log2(STFT_SECONDS * sample_rate)))


def window_values_at(values, times):
    """Los valores por ventana de 10 ms (tomados en el centro de cada ventana) en los tiempos pedidos."""
    centers = (np.arange(len(values)) + 0.5) * ENERGY_WINDOW_SECONDS
    return np.interp(times, centers, values, left=values[0] if len(values) else 0, right=values[-1] if len(values) else 0)


def _frames(signal, frame, hop):
    padded = np.pad(signal, (frame, frame))
    return sliding_window_view(padded, frame)[::hop]


def stft(signal, frame, hop):
    window = np.hanning(frame)
    return np.fft.rfft(_frames(signal, frame, hop) * window, axis=1)


def istft(spectrum, frame, hop, length):
    """Inversa con suma solapada, normalizada por la suma de las ventanas al cuadrado."""
    window = np.hanning(frame)
    pieces = np.fft.irfft(spectrum, n=frame, axis=1) * window
    total = (len(pieces) - 1) * hop + frame
    output = np.zeros(total)
    weights = np.zeros(total)
    for index, piece in enumerate(pieces):
        output[index * hop:index * hop + frame] += piece
        weights[index * hop:index * hop + frame] += window ** 2
    output /= np.where(weights > 1e-8, weights, 1.0)
    return output[frame:frame + length]


def _mean_power(mono, sample_rate, mask_times):
    """Espectro de potencia promedio de los cuadros centrados en los tiempos pedidos."""
    frame = frame_size(sample_rate)
    window = np.hanning(frame)
    spectra = []
    for time in mask_times:
        start = int(time * sample_rate) - frame // 2
        if start < 0 or start + frame > len(mono):
            continue
        spectra.append(np.abs(np.fft.rfft(mono[start:start + frame] * window)) ** 2)
    return np.mean(spectra, axis=0) if spectra else None, len(spectra)


def room_spectrum(mono, sample_rate, plan):
    """El ruido de la habitación: las pausas sin respiraciones (ni sus fundidos). None si casi no hay pausas."""
    quiet = (~plan.protected) & (plan.breath_weight <= 0) & (plan.broadband_db == plan.broadband_db.min(initial=0))
    times = (np.flatnonzero(quiet) + 0.5) * ENERGY_WINDOW_SECONDS
    spectrum, frames = _mean_power(mono, sample_rate, times[::2])
    return spectrum if frames >= MIN_ROOM_FRAMES else None


def breath_gain(room, power, sample_rate, frame):
    """Ganancia por cuadro y por frecuencia para que la respiración quede al nivel de la habitación (nunca sube nada).
    power: la potencia de cada cuadro (cuadros × frecuencias), suavizada en frecuencia y en tiempo para que la ganancia
    no salte de un cuadro a otro («ruido musical»). Cuadro por cuadro, porque una respiración arranca fuerte y se apaga:
    con una sola ganancia para toda, el arranque quedaba hasta 13 dB sobre el fondo (IMG_4554, 44,29 s)."""
    bins = max(1, int(round(BREATH_SPECTRUM_SMOOTHING_HZ / (sample_rate / frame))))
    kernel = np.ones(bins) / bins
    smoothed = np.apply_along_axis(lambda row: np.convolve(row, kernel, mode="same"), 1, power)
    smoothed = np.apply_along_axis(lambda column: np.convolve(column, np.ones(BREATH_TIME_SMOOTHING_FRAMES) /
                                                              BREATH_TIME_SMOOTHING_FRAMES, mode="same"), 0, smoothed)
    # Un cuadro de ruido de habitación solo ya fluctúa alrededor de su promedio: sin margen, la ganancia bajaría también
    # esas fluctuaciones y la respiración quedaría por debajo del fondo (5 a 8 dB en IMG_4554), como un agujero.
    allowed = room[None, :] * 10 ** (BREATH_ROOM_HEADROOM_DB / 10)
    return np.sqrt(np.clip(allowed / (smoothed + POWER_EPSILON), 0.0, 1.0))


def _lower_breath(audio, sample_rate, plan, breath, room):
    frame = frame_size(sample_rate)
    hop = frame // OVERLAP_FACTOR
    margin = PAUSE_FADE_SECONDS + frame / sample_rate
    first = max(0, int((breath.start - margin) * sample_rate))
    last = min(len(audio), int((breath.end + margin) * sample_rate))
    length = last - first
    spectra = [stft(audio[first:last, channel].astype(np.float64), frame, hop) for channel in range(audio.shape[1])]
    power = np.abs(np.mean(spectra, axis=0)) ** 2
    frame_times = (first + np.arange(len(power)) * hop - frame / 2) / sample_rate
    weight = np.clip(window_values_at(plan.breath_weight, frame_times), 0.0, 1.0)[:, None]
    spectral = 1.0 - weight * (1.0 - breath_gain(room, power, sample_rate, frame))
    for channel, spectrum in enumerate(spectra):
        audio[first:last, channel] = istft(spectrum * spectral, frame, hop, length).astype(audio.dtype)


def apply_plan(audio, sample_rate, plan):
    """El audio (muestras × canales, segundos del crudo) con las respiraciones y el fondo bajados. No lo modifica:
    devuelve una copia."""
    processed = np.array(audio, dtype=np.float32, copy=True)
    if not plan.changes_anything:
        return processed
    room = room_spectrum(processed.mean(axis=1).astype(np.float64), sample_rate, plan) if plan.breaths else None
    if room is not None:
        for breath in plan.breaths:
            _lower_breath(processed, sample_rate, plan, breath, room)
    if plan.background_db > 0:
        times = np.arange(len(processed)) / sample_rate
        gain = 10 ** (window_values_at(plan.broadband_db, times) / 20)
        processed *= gain[:, None].astype(np.float32)
    return processed
