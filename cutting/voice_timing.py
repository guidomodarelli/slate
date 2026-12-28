"""Local cadence changes on isolated speech. Never alter the input recording."""
import math
from dataclasses import dataclass

import numpy as np

# Local timing limits. More extensive changes require an edit of the entire sequence.
MAX_TEMPO_CHANGE = 0.08
MIN_PHRASE_SECONDS = .4
WINDOW_SECONDS = .024
SEARCH_SECONDS = .012
CLOCK_PENALTY = .025


def _matching_position(reference, target, predicted, radius):
    """Align waveforms by similarity while preserving transitions and phrase timing."""
    width = len(target)
    first = max(0, predicted - radius)
    last = min(len(reference) - width, predicted + radius)
    region = reference[first:last + width]
    energy = np.empty(len(region) + 1)
    energy[0] = 0
    np.cumsum(region * region, dtype=np.float64, out=energy[1:])
    norms = energy[width:] - energy[:-width] + np.dot(target, target)
    similarity = 2 * np.correlate(region, target, mode="valid") / np.maximum(norms, 1e-12)
    offset = (np.arange(first, last + 1) - predicted) / radius
    return first + int(np.argmax(similarity - CLOCK_PENALTY * offset**2))


def phrase_tempo(samples, target_frames, rate):
    """Apply WSOLA time scaling with a common alignment across channels."""
    if (samples.ndim != 2 or not samples.shape[1] or not np.issubdtype(samples.dtype, np.floating)
            or not np.isfinite(samples).all() or not math.isfinite(rate) or rate < 8000
            or type(target_frames) is not int or min(target_frames, len(samples)) < MIN_PHRASE_SECONDS * rate):
        raise ValueError("Cadencia · Usá una frase completa, con muestras flotantes por canal y duración suficiente.")
    if len(samples) == target_frames:
        return samples.copy()
    speed = len(samples) / target_frames
    if abs(speed - 1) > MAX_TEMPO_CHANGE + 1e-9:
        raise ValueError("Cadencia · El cambio de velocidad supera el margen de un retoque de frase.")

    window = round(WINDOW_SECONDS * rate)
    radius = round(SEARCH_SECONDS * rate)
    fade = np.sin(np.linspace(0, np.pi / 2, window))[:, None] ** 2
    result = np.empty((target_frames, samples.shape[1]), dtype=samples.dtype)
    result[:2 * window] = samples[:2 * window]
    reference = np.ascontiguousarray(samples[:, -1], dtype=np.float32)
    position = window
    while position + 2 * window + radius < target_frames:
        # Keep one extra window to finish the transition in the next step.
        predicted = min(round(position * speed), len(samples) - 2 * window)
        source = _matching_position(reference[:-window], result[position:position + window, -1].astype(np.float32),
                                    predicted, radius)
        result[position:position + window] *= 1 - fade
        result[position:position + window] += samples[source:source + window] * fade
        result[position + window:position + 2 * window] = samples[source + window:source + 2 * window]
        position += window
    tail = samples[-(target_frames - position):]
    result[position:position + window] *= 1 - fade
    result[position:position + window] += tail[:window] * fade
    result[position + window:] = tail[window:]
    return result


@dataclass(frozen=True)
class TimingChange:
    """Original interval and target duration in seconds."""
    start: float
    end: float
    duration: float
    reason: str
    fade_out: float = .005
    fade_in: float = .005


ROOM_PEAK = 10 ** (-44 / 20)
MAX_ADDED_PAUSE = .25
MAX_DRIFT = .20


def _map_edge(time, changes, *, start):
    offset = 0.
    for change in changes:
        if time < change.start or (time == change.start and not start):
            break
        span = change.end - change.start
        if time < change.end:
            return change.start + offset + (time - change.start) * change.duration / span
        offset += change.duration - span
    return time + offset


def _validate_change(change, words, source, target_size, rate):
    if not isinstance(change.reason, str) or not change.reason.strip():
        raise ValueError(f"Cadencia · Falta el motivo del ajuste en {change.start:g} s.")
    if len(source) and target_size:
        return
    if any(word["start"] < change.end and word["end"] > change.start for word in words):
        raise ValueError(f"Cadencia · La pausa de {change.start:g} s partiría una palabra.")
    if len(source) and np.max(np.abs(source)) > ROOM_PEAK:
        raise ValueError(f"Cadencia · El tramo a acortar en {change.start:g} s contiene señal. Escuchá la unión.")
    if not len(source) and not 0 < target_size <= round(MAX_ADDED_PAUSE * rate):
        raise ValueError(f"Cadencia · Revisá la pausa nueva en {change.start:g} s.")


def _fade(size):
    return np.sin(np.linspace(0, np.pi / 2, size))[:, None] ** 2


def retime_voiceover(samples, rate, words, changes, room):
    """Apply a plan chosen by listening to the voiceover. Return a copy and synchronized words.

    All channels must belong to one studio track. Use studio_edit.rehearse in production.
    Exclude music, effects and on-camera speech. All borrowed time must be returned by
    the exact end of the track. Review both the audio and the action after retiming.
    """
    if (not words or not isinstance(rate, int) or rate < 8000 or samples.ndim != 2
            or not len(samples) or not samples.shape[1] or not np.issubdtype(samples.dtype, np.floating)
            or not np.isfinite(samples).all() or np.max(np.abs(samples)) >= 1):
        raise ValueError("Cadencia · Revisá la locución aislada, el nivel y la transcripción.")
    if (room.ndim != 2 or not len(room) or room.shape[1] != samples.shape[1] or not np.isfinite(room).all()
            or np.max(np.abs(room)) > ROOM_PEAK):
        raise ValueError("Cadencia · Elegí un fondo de la misma toma sin voz ni golpes.")
    changes = tuple(changes)
    position = offset = 0
    parts = []
    for change in changes:
        times = (change.start, change.end, change.duration, change.fade_out, change.fade_in)
        if not all(math.isfinite(time) and time >= 0 for time in times):
            raise ValueError("Cadencia · Revisá los tiempos y las duraciones de los retoques.")
        left, right, size, release, attack = (round(time * rate) for time in times)
        if not position <= left <= right <= len(samples):
            raise ValueError(f"Cadencia · Revisá el orden y los límites del tramo de {change.start:g} s.")
        original = samples[left:right]
        _validate_change(change, words, original, size, rate)
        offset += size - len(original)
        if abs(offset) > MAX_DRIFT * rate:
            raise ValueError(f"Cadencia · La voz se aleja demasiado de la imagen en {change.start:g} s.")
        lead = samples[position:left].copy()
        parts.append(lead)
        if len(original) and size:
            adjusted = phrase_tempo(original, size, rate)
            position = right
        else:
            if (min(release, attack) < 2 or release > len(lead) or right + attack > len(samples)
                    or size > len(room) or (size and attack * 2 > size)):
                raise ValueError(f"Cadencia · Falta ambiente o margen de fundido en {change.start:g} s.")
            lead[-release:] *= _fade(release)[::-1]
            adjusted = room[:size].copy()
            if size:
                adjusted[:attack] *= _fade(attack)
                adjusted[-attack:] *= _fade(attack)[::-1]
            position = right + attack
            adjusted = np.concatenate((adjusted, samples[right:position] * _fade(attack)))
        parts.append(adjusted)
    if offset:
        raise ValueError(f"Cadencia · El plan desplazaría el final {offset / rate:+.3f} s. Reequilibrá las pausas.")
    parts.append(samples[position:])
    result = np.concatenate(parts).astype(samples.dtype, copy=False)
    transcript = [
        {**word, "start": round(_map_edge(word["start"], changes, start=True), 6),
         "end": round(_map_edge(word["end"], changes, start=False), 6)}
        for word in words
    ]
    if (any(not 0 <= word["start"] < word["end"] <= len(result) / rate for word in transcript)
            or any(before["start"] > after["start"] for before, after in zip(transcript, transcript[1:]))):
        raise ValueError("Cadencia · Hay palabras fuera de orden o sin tiempo para escucharse.")
    return result, transcript
