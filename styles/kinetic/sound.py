"""Efectos de sonido sintetizados (sin descargar nada): whoosh, golpe grave y click, mezclados con tu voz.

Dónde cae cada efecto (M24): un SoundEvent se ubica por su principio (ALIGN_START, lo de siempre) o por su pico
medido (ALIGN_PEAK, con peak_sound): el máximo de su envolvente cae justo en el segundo pedido. Un whoosh tiene su pico
a los ~0,27 s y un «ding» a los 0,23 s; un click, un pop o un golpe, casi al principio. Los planes de antes compensaban
a mano (SoundEvent(leak.peak_time - 0.13, "whoosh")) y siguen sonando igual porque el principio es lo de siempre; los
planes nuevos usan peak_sound(segundo, tipo) y ponen el segundo en el que tiene que pegar (el corte, el destello, la
palabra), sin restar nada.
"""
import math
import subprocess
import wave
from dataclasses import dataclass

import numpy as np

from video_io import FFMPEG

SAMPLE_RATE = 48000
CHANNELS = 2
PEAK_LIMIT = 0.97
SOUND_KINDS = ("whoosh", "soft_whoosh", "impact", "click", "chime", "pop", "tick")
DEFAULT_GAIN_DB = {"whoosh": -22.0, "soft_whoosh": -29.0, "impact": -27.0, "click": -20.0, "chime": -21.0,
                   "pop": -22.0, "tick": -30.0}
CHIME_NOTES_HZ = (1046.5, 1318.5, 1568.0, 2093.0)
CHIME_NOTE_SECONDS = 0.075
ALIGN_START = "start"   # el efecto arranca en el segundo pedido (lo de siempre: los planes viejos compensan a mano)
ALIGN_PEAK = "peak"     # el pico medido del efecto cae en el segundo pedido (los planes nuevos, con peak_sound)
SOUND_ALIGNMENTS = (ALIGN_START, ALIGN_PEAK)
# La envolvente es el volumen eficaz (RMS) en una ventana centrada de 10 ms: sigue la forma del whoosh sin saltar con
# el ruido y corre un transitorio (un click) a lo sumo medio ventana, 5 ms (un octavo de cuadro a 25 cps).
ENVELOPE_WINDOW_SECONDS = 0.01


@dataclass
class SoundEvent:
    """Un efecto en el segundo time del reel. align dice qué parte del efecto cae ahí: su principio (ALIGN_START, lo
    de siempre) o su pico medido (ALIGN_PEAK, lo que usan los planes nuevos con peak_sound)."""
    time: float
    kind: str
    gain_db: float = None
    align: str = ALIGN_START

    def __post_init__(self):
        if self.kind not in SOUND_KINDS:
            raise ValueError(f"SoundEvent: tipo «{self.kind}» desconocido; usá uno de {SOUND_KINDS}")
        if self.align not in SOUND_ALIGNMENTS:
            raise ValueError(f"SoundEvent: align «{self.align}» desconocido; usá uno de {SOUND_ALIGNMENTS}")
        if self.gain_db is None:
            self.gain_db = DEFAULT_GAIN_DB[self.kind]


def peak_sound(time, kind, gain_db=None):
    """Un efecto con su pico medido justo en time (el corte, el destello, la palabra): lo de los planes nuevos (M24)."""
    return SoundEvent(time, kind, gain_db, ALIGN_PEAK)


def _one_pole_lowpass(signal, cutoffs_hz):
    """Filtro pasa bajos de un polo con frecuencia de corte que cambia en el tiempo."""
    output = np.empty_like(signal)
    state = 0.0
    coefficients = 1 - np.exp(-2 * math.pi * cutoffs_hz / SAMPLE_RATE)
    for index, (sample, coefficient) in enumerate(zip(signal, coefficients)):
        state += coefficient * (sample - state)
        output[index] = state
    return output


def whoosh(duration=0.55, seed=0):
    """Ruido filtrado que sube y baja de brillo, con paneo de izquierda a derecha."""
    rng = np.random.default_rng(seed)
    count = int(duration * SAMPLE_RATE)
    progress = np.linspace(0, 1, count, dtype=np.float32)
    sweep = np.sin(np.pi * progress) ** 2
    noise = rng.standard_normal(count).astype(np.float32)
    bright = _one_pole_lowpass(noise, 250 + 5200 * sweep)
    dull = _one_pole_lowpass(noise, 120 + 900 * sweep)
    band = (bright - 0.6 * dull) * (sweep ** 1.3)
    band /= max(1e-6, np.abs(band).max())
    pan = np.clip(progress, 0, 1)
    return np.stack([band * np.cos(pan * np.pi / 2), band * np.sin(pan * np.pi / 2)], axis=1) * 1.3


def impact(duration=0.8, seed=1):
    """Golpe grave: seno que cae de 95 a 42 Hz con un chasquido de ruido al principio."""
    rng = np.random.default_rng(seed)
    count = int(duration * SAMPLE_RATE)
    seconds = np.arange(count, dtype=np.float32) / SAMPLE_RATE
    frequency = 42 + 53 * np.exp(-seconds / 0.09)
    phase = 2 * np.pi * np.cumsum(frequency) / SAMPLE_RATE
    body = np.sin(phase) * np.exp(-seconds / 0.22)
    crack = _one_pole_lowpass(rng.standard_normal(count).astype(np.float32), np.full(count, 2500.0)) * np.exp(-seconds / 0.025)
    mixed = np.tanh(1.6 * (body + 0.9 * crack))
    mixed /= max(1e-6, np.abs(mixed).max())
    return np.stack([mixed, mixed], axis=1)


def click(seed=2):
    """Click corto de mouse."""
    rng = np.random.default_rng(seed)
    count = int(0.05 * SAMPLE_RATE)
    seconds = np.arange(count, dtype=np.float32) / SAMPLE_RATE
    tone = np.sin(2 * np.pi * 2900 * seconds) * np.exp(-seconds / 0.006)
    tick = rng.standard_normal(count).astype(np.float32) * np.exp(-seconds / 0.002)
    mixed = tone + 0.5 * tick
    mixed /= max(1e-6, np.abs(mixed).max())
    return np.stack([mixed, mixed], axis=1)


def chime():
    """«Ding» ascendente de cuatro notas (subir de nivel)."""
    note_count = int(CHIME_NOTE_SECONDS * SAMPLE_RATE)
    tail = int(0.5 * SAMPLE_RATE)
    total = np.zeros(note_count * len(CHIME_NOTES_HZ) + tail, np.float32)
    for index, frequency in enumerate(CHIME_NOTES_HZ):
        seconds = np.arange(note_count + tail, dtype=np.float32) / SAMPLE_RATE
        tone = (np.sin(2 * np.pi * frequency * seconds) + 0.3 * np.sin(4 * np.pi * frequency * seconds)) * np.exp(-seconds / 0.16)
        start = index * note_count
        total[start:start + len(tone)] += tone
    total /= max(1e-6, np.abs(total).max())
    return np.stack([total, total], axis=1)


def pop():
    """«Pop» corto que sube de tono (algo que aparece)."""
    count = int(0.09 * SAMPLE_RATE)
    seconds = np.arange(count, dtype=np.float32) / SAMPLE_RATE
    frequency = 320 + 900 * seconds / seconds[-1]
    wave = np.sin(2 * np.pi * np.cumsum(frequency) / SAMPLE_RATE) * np.exp(-seconds / 0.03)
    wave /= max(1e-6, np.abs(wave).max())
    return np.stack([wave, wave], axis=1)


def tick(seed=3):
    """Tecla suave (se escribe en el buscador)."""
    rng = np.random.default_rng(seed)
    count = int(0.025 * SAMPLE_RATE)
    seconds = np.arange(count, dtype=np.float32) / SAMPLE_RATE
    wave = rng.standard_normal(count).astype(np.float32) * np.exp(-seconds / 0.004)
    wave += 0.6 * np.sin(2 * np.pi * 4200 * seconds) * np.exp(-seconds / 0.003)
    wave /= max(1e-6, np.abs(wave).max())
    return np.stack([wave, wave], axis=1)


SYNTHESIZERS = {
    "whoosh": lambda seed: whoosh(0.55, seed),
    "soft_whoosh": lambda seed: whoosh(0.38, seed),
    "impact": lambda seed: impact(0.8, seed),
    "click": lambda seed: click(seed),
    "chime": lambda seed: chime(),
    "pop": lambda seed: pop(),
    "tick": lambda seed: tick(seed),
}


def envelope_peak_seconds(samples):
    """En qué segundo, desde su primera muestra, está el máximo de la envolvente de un sonido (muestras × canales):
    el volumen eficaz en una ventana centrada de ENVELOPE_WINDOW_SECONDS."""
    power = np.square(np.asarray(samples, np.float64)).mean(axis=1)
    window = max(1, int(ENVELOPE_WINDOW_SECONDS * SAMPLE_RATE))
    envelope = np.convolve(power, np.ones(window) / window, mode="same")
    return float(np.argmax(envelope)) / SAMPLE_RATE


def effect_peak_seconds(kind, seed=0):
    """Dónde tiene su pico un efecto de ese tipo (con esa semilla, que es su lugar en la lista de efectos del plan)."""
    if kind not in SYNTHESIZERS:
        raise ValueError(f"sound.effect_peak_seconds: tipo «{kind}» desconocido; usá uno de {SOUND_KINDS}")
    return envelope_peak_seconds(SYNTHESIZERS[kind](seed))


def effect_start_sample(event, effect):
    """La muestra del reel donde arranca el efecto: la de event.time o, con ALIGN_PEAK, la que deja su pico ahí.

    Con el principio se redondea como siempre (hacia abajo), así un plan viejo suena muestra por muestra igual."""
    if event.align == ALIGN_PEAK:
        return int(round((event.time - envelope_peak_seconds(effect)) * SAMPLE_RATE))
    return int(event.time * SAMPLE_RATE)


def mix_effect(mix, effect, start):
    """Suma effect a mix desde la muestra start. Lo que cae antes del principio o después del final del reel se
    recorta (un efecto con el pico al principio del reel arranca antes de que empiece)."""
    first = max(0, -start)
    begin = max(0, start)
    end = min(len(mix), start + len(effect))
    if end <= begin or first >= len(effect):
        return
    mix[begin:end] += effect[first:first + end - begin]


def extract_voice(video_path):
    result = subprocess.run([FFMPEG, "-v", "error", "-i", video_path, "-vn", "-ac", str(CHANNELS), "-ar", str(SAMPLE_RATE),
                             "-f", "s16le", "-"], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"sound.extract_voice: ffmpeg no pudo leer el audio de «{video_path}»: "
                           f"{result.stderr.decode(errors='replace').strip()}")
    return np.frombuffer(result.stdout, np.int16).reshape(-1, CHANNELS).astype(np.float32) / 32768


def build_soundtrack(video_path, events, output_wav):
    """Tu voz + los efectos, sin pasarse de volumen. Escribe un wav y devuelve su ruta."""
    voice = extract_voice(video_path)
    mix = voice.copy()
    for seed, event in enumerate(events):
        effect = SYNTHESIZERS[event.kind](seed) * 10 ** (event.gain_db / 20)
        mix_effect(mix, effect, effect_start_sample(event, effect))
    peak = np.abs(mix).max()
    if peak > PEAK_LIMIT:
        mix *= PEAK_LIMIT / peak
    with wave.open(output_wav, "wb") as wav_file:
        wav_file.setnchannels(CHANNELS)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes((mix * 32767).astype(np.int16).tobytes())
    return output_wav
