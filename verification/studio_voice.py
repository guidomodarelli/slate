"""Time-aligned speech processing at the native Kinetic sample rate. No pitch or timing resynthesis."""

import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np

from reel_contracts import REEL_AUDIO_SAMPLE_RATE
from thresholds import FFMPEG, FFPROBE

CHANNELS = 2
AAC_FRAME_SAMPLES = 1024
# A final consonant or syllable can be shorter than the mix analysis window.
UNCHANGED_WINDOW_SECONDS = .08
UNCHANGED_SIMILARITY = .99995
MIN_AUDIBLE_RMS = .002


WINDOW = 1920
HOP = WINDOW // 4
LEVEL_HOP = 96
MAX_SECONDS = 12
PREDICTION_DELAY = 3
PREDICTION_TAPS = 10
LATE_FRACTION = 0.39
HEADROOM_DB = -2.4
# Frequency (Hz), level (dB). No makeup above the source bandwidth.
TONE = (
    (1, -90),
    (25, -38),
    (50, -15),
    (70, -3.5),
    (95, 2.1),
    (140, 3.35),
    (185, 1.8),
    (240, 1.1),
    (300, -0.7),
    (400, -2.75),
    (520, -4.3),
    (680, -2.3),
    (890, 0.4),
    (1250, -1.7),
    (1650, 0.45),
    (2400, 3.05),
    (3300, 3.85),
    (4300, 2.0),
    (5500, 1.25),
    (7200, 2.1),
    (9000, 3.8),
    (12500, 4.9),
    (16500, 3.0),
    (21000, -12),
)
SIBILANCE = (
    (2100, 0),
    (3800, 0.28),
    (5200, 1),
    (7000, 1),
    (10000, 0.78),
    (14500, 0.61),
)
LOW_MIDS = ((180, 0), (350, 0.69), (500, 1), (660, 0.73), (960, 0))


def _without_aac_padding(path, samples):
    """Discard only decoder fill after the last sample declared in the source stream.

    A decoded AAC packet can extend past the edit. Measuring this extra tail as
    a word makes a correct cut look like a dropout at its exact last frame.
    """
    result = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "a:0", "-show_entries",
                             "stream=codec_name,duration,sample_rate", "-of", "json", str(path)],
                            capture_output=True)
    if result.returncode:
        raise RuntimeError(f"Voz · No pude consultar la duración de «{path.name}» con ffprobe.")
    stream, = json.loads(result.stdout)["streams"]
    if stream.get("codec_name") == "aac" and stream.get("duration"):
        stop = round(float(stream["duration"]) * REEL_AUDIO_SAMPLE_RATE)
        maximum = round(AAC_FRAME_SAMPLES * REEL_AUDIO_SAMPLE_RATE / int(stream["sample_rate"]))
        if stop > 0 and 0 < len(samples) - stop <= maximum:
            return samples[:stop]
    return samples


def decode_audio(media_path, operation="decode_audio", *, seconds=None, expected_digest=None):
    """Decode at 48 kHz. With a selection, decode exactly the bytes that passed validation."""
    path = Path(media_path)
    snapshot = None
    if expected_digest is not None:
        snapshot = path.read_bytes()
        if path.is_symlink() or hashlib.sha256(snapshot).hexdigest() != expected_digest:
            raise ValueError(f"{operation} · El máster cambió antes de mezclar. Recuperá la escucha elegida de cuts.")
    limit = [] if seconds is None else ["-t", str(seconds)]
    command = [FFMPEG, "-v", "error", "-i", path if snapshot is None else "pipe:0", *limit,
               "-vn", "-ac", str(CHANNELS), "-ar", str(REEL_AUDIO_SAMPLE_RATE), "-f", "s16le", "-"]
    result = subprocess.run(command, input=snapshot, capture_output=True)
    if result.returncode != 0 or not result.stdout:
        detail = result.stderr.decode(errors="replace").strip()[:200]
        raise RuntimeError(f"{operation} · ffmpeg no pudo leer la pista de «{path.name}». {detail}")
    samples = np.frombuffer(result.stdout, "<i2").reshape(-1, CHANNELS).astype(np.float32) / 32768
    if seconds is None and snapshot is None and path.suffix.casefold() != ".wav":
        return _without_aac_padding(path, samples)
    return samples


def reject_unprocessed(reference, master, rate):
    """Detect phrases spliced from the source even after changing gain or container."""
    length = min(len(reference), len(master))
    width = min(length, round(rate * UNCHANGED_WINDOW_SECONDS))
    if not width:
        raise ValueError("Voz · Falta la señal de origen o el máster de estudio.")
    last = length - width
    for offset in range(0, last + max(1, width // 2), max(1, width // 2)):
        start = min(last, offset)
        before, after = [array[start:start + width].mean(axis=1, dtype=np.float64) for array in (reference, master)]
        if np.mean(before**2) < MIN_AUDIBLE_RMS**2:
            continue
        norm = np.sqrt(np.sum(before**2) * np.sum(after**2))
        if norm and np.sum(before * after) >= UNCHANGED_SIMILARITY * norm:
            raise ValueError(f"Voz · En {start / rate:.2f} s aparece la toma sin procesar. "
                             "Reconstruí esa frase desde la voz de estudio.")


def _amplitude(level):
    return 10.0 ** (level / 20)


def _db(amplitude):
    return 20 * np.log10(np.maximum(1.0e-12, amplitude))


def _smooth(values, sigma):
    radius = int(4 * sigma + 0.5)
    taps = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    return np.convolve(
        np.pad(values, radius, mode="symmetric"), taps / taps.sum(), mode="valid"
    )


def _maximum(values, count):
    padded = np.pad(values, (count // 2, (count - 1) // 2), mode="edge")
    return np.lib.stride_tricks.sliding_window_view(padded, count).max(axis=1)


def _follow(values, attack, release, step):
    """Use separate time constants for syllable attacks and for natural decays."""
    result = np.empty_like(values)
    last = values[0]
    rise, fall = (1 - np.exp(-step / interval) for interval in (attack, release))
    for index, target in enumerate(values):
        last += (target - last) * (rise if target > last else fall)
        result[index] = last
    return result


def _prediction(spectrum):
    """Estimate delayed energy, excluding the first 30 ms to retain direct speech."""
    taps = PREDICTION_TAPS
    if len(spectrum) < 4 * taps:
        return spectrum
    current = spectrum.T
    history = np.pad(current, ((0, 0), (taps + PREDICTION_DELAY - 1, 0)))
    delayed = np.lib.stride_tricks.sliding_window_view(history, taps, axis=1)[
        :, : len(spectrum)
    ]
    result = current.copy()
    for _ in range(3):
        power = np.abs(result) ** 2
        power = np.lib.stride_tricks.sliding_window_view(
            np.pad(power, ((0, 0), (1, 1)), mode="edge"), 3, axis=1
        ).mean(2)
        weights = 1 / np.maximum(power, power.max(1, keepdims=True) * 0.0006 + 1.0e-12)
        # Bound the workspace for the weighted normal equations.
        for start in range(0, len(current), 48):
            group = slice(start, start + 48)
            design = delayed[group]
            weighted = design.conj().swapaxes(-1, -2) * weights[group, None, :]
            normal = weighted @ design
            scale = normal.trace(axis1=-1, axis2=-2).real / taps
            regularized = normal + np.eye(taps)[None, :, :] * (
                scale[:, None, None] * 0.013 + 1.0e-5
            )
            coefficients = np.linalg.solve(
                regularized, weighted @ current[group, :, None]
            )
            result[group] = current[group] - np.squeeze(design @ coefficients, axis=-1)
    return result.T


def _spectral(samples, rate):
    """Trim room reflections and dynamically control resonances and sibilance."""
    pad = WINDOW // 2
    padded = np.pad(samples, (pad, pad + (-len(samples)) % HOP))
    frames = np.lib.stride_tricks.sliding_window_view(padded, WINDOW)[::HOP]
    window = np.hanning(WINDOW + 1)[:-1]
    bins = np.fft.rfftfreq(WINDOW, 1 / rate)
    spectrum = np.fft.rfft(frames * window) / window.sum()
    band = spectrum[:, bins <= 11500]
    spectrum[:, bins <= 11500] = band + LATE_FRACTION * (_prediction(band) - band)
    power = abs(spectrum) ** 2

    def region(low, high):
        return _db(np.sqrt(power[:, (bins >= low) & (bins < high)].sum(axis=1) * 4 / 3))

    def curve(points):
        frequency, level = zip(*points)
        return np.interp(np.log2(np.maximum(bins, 1)), np.log2(frequency), level)

    speech = region(125, 3800)
    hiss = region(4350, 11000)
    box = region(330, 730)
    reference = np.percentile(speech, 90)
    de_ess = np.clip((hiss - reference + 13) * 0.57, 0, 7) * np.clip(
        (hiss - speech + 16) / 14, 0, 1
    )
    de_box = np.clip((box - reference + 5) * 0.26, 0, 2.2) * np.clip(
        (box - speech + 5) / 3, 0, 1
    )
    voice = np.maximum(speech, hiss - 1)
    residual = np.clip((reference - 26 - _maximum(voice, 5)) * 0.42, 0, 5)
    past = _follow(voice, 0.009, 0.065, HOP / rate)
    residual += np.clip((past - voice - 4) * 0.28, 0, 3.1) * np.clip(
        (reference - 10 - voice) / 12, 0, 1
    )
    tone = curve(TONE) - np.outer(1.19 * _smooth(de_ess, 0.85), curve(SIBILANCE))
    tone -= np.outer(_smooth(de_box, 1.6), curve(LOW_MIDS))
    tone -= 0.95 * _smooth(residual, 1.5)[:, None]
    shaped = np.fft.irfft(spectrum * _amplitude(tone)) * (window * window.sum())
    output = np.zeros_like(padded)
    weight = np.zeros_like(padded)
    for index, frame in enumerate(shaped):
        span = slice(index * HOP, index * HOP + WINDOW)
        output[span] += frame
        weight[span] += window**2
    usable = slice(pad, pad + len(samples))
    return output[usable] / weight[usable]


def _dynamics(samples, rate):
    """Apply limited gain riding and keep the source cadence and quiet breaths."""
    blocks = np.pad(samples, (0, (-len(samples)) % LEVEL_HOP)).reshape(-1, LEVEL_HOP)
    level = _db(np.sqrt(np.mean(blocks**2, axis=1)))
    fast = _follow(_maximum(level, 6), 0.015, 0.112, LEVEL_HOP / rate)
    slow = _smooth(np.maximum(level, -40), 160)
    compression = np.maximum(0, fast - np.percentile(fast, 85) + 6.2) * 0.365
    lift = np.clip((np.median(slow) - slow) * 0.21, -1.2, 1.2)
    return samples * _amplitude(
        np.interp(
            np.arange(len(samples)),
            np.arange(len(blocks)) * LEVEL_HOP,
            _smooth(lift - compression, 2),
        )
    )


def _control_peaks(signal, rate):
    """Limit short peaks with lookahead instead of turning down a whole sentence."""
    rms = np.sqrt(np.mean(signal**2))
    if not rms:
        return signal
    limit = rms * _amplitude(18 + HEADROOM_DB)
    if np.max(abs(signal)) <= limit:
        return signal
    blocks = np.pad(abs(signal), (0, (-len(signal)) % LEVEL_HOP)).reshape(-1, LEVEL_HOP)
    events = np.maximum(0, _db(_maximum(blocks.max(1), 5) / limit))
    attenuation = _smooth(_follow(events, 0.0007, 0.045, LEVEL_HOP / rate), 0.73)
    return signal * _amplitude(
        -np.interp(
            np.arange(len(signal)), np.arange(len(blocks)) * LEVEL_HOP, attenuation
        )
    )


def studio_voice(mono, rate):
    """Process one confirmed human recording in overlapping windows with bounded working memory."""
    if rate != REEL_AUDIO_SAMPLE_RATE or mono.ndim != 1 or not mono.size or not np.isfinite(mono).all():
        raise ValueError(
            "Voz de estudio · Usá una pista de voz mono a 48 kHz con muestras válidas."
        )
    reference = float(np.sqrt(np.mean(mono.astype(np.float64) ** 2)))
    if reference < 1.0e-7:
        return mono.copy()
    # The mix sets absolute loudness. Calibrate the detectors and restore relative take levels here.
    normalized = mono.astype(np.float64) * (0.09 / reference)
    length = MAX_SECONDS * rate
    overlap = rate // 4
    result = np.empty_like(normalized)
    for start in range(0, len(normalized), length - overlap):
        stop = min(start + length, len(normalized))
        part = _spectral(normalized[start:stop], rate)
        if start:
            part[:overlap] = result[start : start + overlap] + (
                part[:overlap] - result[start : start + overlap]
            ) * np.linspace(0, 1, overlap)
        result[start:stop] = part
        if stop == len(normalized):
            break
    result = _control_peaks(_dynamics(result, rate), rate)
    peak = np.max(abs(result))
    if not np.isfinite(peak) or peak <= 0:
        raise ValueError(
            "Voz de estudio · Revisá la pista de entrada. El tratamiento no dejó una señal válida."
        )
    gain = min(reference / np.sqrt(np.mean(result**2)), _amplitude(HEADROOM_DB) / peak)
    return (result * gain).astype(np.float32)


def validate_master(voice, sources, master):
    """Both direct and retimed masters must match the cut's shape and preserve headroom."""
    from voice_origin import HUMAN

    if not sources or any(source.origin != HUMAN for source in sources):
        raise ValueError("Voz de estudio · Un máster humano requiere todas las fuentes reales confirmadas.")
    if (master.shape != voice.shape or not master.size or not np.isfinite(master).all()
            or np.max(np.abs(master)) >= 1):
        raise ValueError("Voz de estudio · El máster debe conservar la duración y los canales sin saturar.")


def prepare_dialogue(voice, sources, rate, master=None):
    """Apply speech processing exactly once, leaving synthetic pieces sample-identical."""
    from voice_origin import HUMAN

    if master is not None:
        validate_master(voice, sources, master)
        reject_unprocessed(voice, master, rate)
        # Check each second for the same time-aligned recording, not the speaker's biometric identity.
        for first in range(0, len(voice), rate):
            start, finish = first, first + rate
            before, after = [
                samples[start:finish].mean(axis=1, dtype=np.float64)
                for samples in (voice, master)
            ]
            product = np.sum(before * after)
            norm = np.sqrt(np.sum(before**2) * np.sum(after**2))
            if np.max(abs(before)) > 0.001 and (not norm or product < 0.75 * norm):
                raise ValueError(
                    f"Voz de estudio · El máster y la locución no coinciden a los {first / rate:g} s."
                )
        return master

    result = voice.copy()
    start = 0
    until = 0.0
    for index, source in enumerate(sources):
        until += source.duration or len(voice) / rate
        stop = round(until * rate)
        if index == len(sources) - 1 and abs(stop - len(voice)) <= rate * 0.08:
            stop = len(voice)
        if stop <= start or stop > len(voice):
            raise ValueError(
                "Voz de estudio · Las duraciones del montaje no coinciden con sus fuentes."
            )
        if source.origin == HUMAN:
            piece = voice[start:stop]
            if np.array_equal(piece[:, 0], piece[:, -1]):
                result[start:stop] = studio_voice(piece[:, 0], rate)[:, None]
            else:
                for channel in range(piece.shape[1]):
                    result[start:stop, channel] = studio_voice(piece[:, channel], rate)
        start = stop
    if start != len(voice):
        raise ValueError(
            "Voz de estudio · Revisá la duración total de las piezas antes de mezclar."
        )
    return result
