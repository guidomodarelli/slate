"""Efectos de sonido sintetizados (sin descargar nada): whoosh, golpe grave y click, mezclados con tu voz.

Dónde cae cada efecto (M24): un SoundEvent se ubica por su principio (ALIGN_START, lo de siempre) o por su pico
medido (ALIGN_PEAK, con peak_sound): el máximo de su envolvente cae justo en el segundo pedido. Un whoosh tiene su pico
a los ~0,27 s y un «ding» a los 0,23 s; un click, un pop o un golpe, casi al principio. Los planes de antes compensaban
a mano (SoundEvent(leak.peak_time - 0.13, "whoosh")) y siguen cayendo igual porque el principio es lo de siempre; los
planes nuevos usan peak_sound(segundo, tipo) y ponen el segundo en el que tiene que pegar (el corte o la palabra), sin
restar nada.

Qué tan fuerte suena cada efecto (30/11/2026, con «La cocina» v2): se mide contra la voz, no contra el máximo del
archivo. Antes cada tipo tenía un volumen fijo en dBFS; con una voz baja (la de «La cocina», −39 dBFS en sus partes
fuertes) los golpes y los pop quedaban 9 dB por encima de la voz, y al llevar el reel a −14 LUFS subían con ella. Ahora
la ventana de 50 ms más fuerte de cada efecto queda a SOUND_LEVEL_DB de las partes fuertes de la voz (el percentil 90 de
su volumen en ventanas de 50 ms), según su familia y la intensidad que pide el plan (level):
  · los «boom» (golpe grave y whoosh) pueden ir fuertes, pero de vez en cuando (el verificador cuenta cuántos hay y
    cuán seguidos): sutil −12 dB, medio −6 (si no se pide otra), fuerte 0 (tan fuerte como la voz);
  · los de interfaz o aparición (pop, tick, click, soft_whoosh, chime) van por debajo de la voz: sutil −18 dB (si no
    se pide otra) o medio −12; fuerte no existe para ellos.
Guido: «No siempre todo bajo, no siempre todo alto, no siempre todo sutil, pero no siempre todo intenso. Depende del
video, del contexto, de lo que estás diciendo».
"""
import math
import subprocess
import wave
from dataclasses import dataclass, field

import numpy as np

import kinetic_paths  # noqa: F401  (verification/: el contrato del registro de sonido)
from reel_contracts import (SOUND_FAMILY_ACCENT, SOUND_FAMILY_INTERFACE, SOUND_FAMILY_OF_KIND, SOUND_LEVEL_MEDIUM,
                            SOUND_LEVEL_STRONG, SOUND_LEVEL_SUBTLE)
from video_io import FFMPEG

SAMPLE_RATE = 48000
CHANNELS = 2
PEAK_LIMIT = 0.97
SOUND_KINDS = ("whoosh", "soft_whoosh", "impact", "click", "chime", "pop", "tick")
# dB de la ventana de 50 ms más fuerte del efecto respecto de las partes fuertes de la voz, por familia e intensidad.
# Medido en «La cocina» v2: los pop a +8,9 dB y los golpes a +9 se oían por encima de la voz; los tick a −12 casi no se
# notaban y los soft_whoosh a −2 sobraban. Un efecto de interfaz a −18 se oye sin tapar nada; a −12 se nota más.
SOUND_LEVEL_DB = {
    SOUND_FAMILY_ACCENT: {SOUND_LEVEL_SUBTLE: -12.0, SOUND_LEVEL_MEDIUM: -6.0, SOUND_LEVEL_STRONG: 0.0},
    SOUND_FAMILY_INTERFACE: {SOUND_LEVEL_SUBTLE: -18.0, SOUND_LEVEL_MEDIUM: -12.0},
}
DEFAULT_SOUND_LEVEL = {SOUND_FAMILY_ACCENT: SOUND_LEVEL_MEDIUM, SOUND_FAMILY_INTERFACE: SOUND_LEVEL_SUBTLE}
CHIME_NOTES_HZ = (1046.5, 1318.5, 1568.0, 2093.0)
CHIME_NOTE_SECONDS = 0.075
ALIGN_START = "start"   # el efecto arranca en el segundo pedido (lo de siempre: los planes viejos compensan a mano)
ALIGN_PEAK = "peak"     # el pico medido del efecto cae en el segundo pedido (los planes nuevos, con peak_sound)
SOUND_ALIGNMENTS = (ALIGN_START, ALIGN_PEAK)
# La envolvente es el volumen eficaz (RMS) en una ventana centrada de 10 ms: sigue la forma del whoosh sin saltar con
# el ruido y corre un transitorio (un click) a lo sumo medio ventana, 5 ms (un octavo de cuadro a 25 cps).
ENVELOPE_WINDOW_SECONDS = 0.01
# El volumen con que se compara un efecto con la voz: el RMS en ventanas de 50 ms (lo que dura un golpe o una sílaba
# fuerte), cada 10 ms. Las partes fuertes de la voz son el percentil 90 de esas ventanas: en un reel cortado la voz
# ocupa casi todo el tiempo, así que el 90 cae en lo que se dice fuerte y no en los silencios.
LEVEL_WINDOW_SECONDS = 0.05
LEVEL_HOP_SECONDS = 0.01
VOICE_REFERENCE_PERCENTILE = 90
# Por debajo de esto no hay voz contra la cual medir (un silencio digital da −120)
MIN_VOICE_REFERENCE_DBFS = -70.0
POWER_EPSILON = 1e-12


def sound_family(kind):
    """La familia de un tipo de efecto: SOUND_FAMILY_ACCENT (los «boom») o SOUND_FAMILY_INTERFACE."""
    if kind not in SOUND_FAMILY_OF_KIND:
        raise ValueError(f"sound.sound_family: tipo «{kind}» desconocido; usá uno de {SOUND_KINDS}")
    return SOUND_FAMILY_OF_KIND[kind]


@dataclass
class SoundEvent:
    """Un efecto en el segundo time del reel. level es su intensidad (subtle, medium o strong; si no se pide, la de su
    familia) y align dice qué parte del efecto cae ahí: su principio (ALIGN_START, lo de siempre) o su pico medido
    (ALIGN_PEAK, lo que usan los planes nuevos con peak_sound)."""
    time: float
    kind: str
    level: str = None
    align: str = ALIGN_START

    def __post_init__(self):
        if self.kind not in SOUND_KINDS:
            raise ValueError(f"SoundEvent: tipo «{self.kind}» desconocido; usá uno de {SOUND_KINDS}")
        if self.align not in SOUND_ALIGNMENTS:
            raise ValueError(f"SoundEvent: align «{self.align}» desconocido; usá uno de {SOUND_ALIGNMENTS}")
        family = sound_family(self.kind)
        if self.level is None:
            self.level = DEFAULT_SOUND_LEVEL[family]
        if self.level not in SOUND_LEVEL_DB[family]:
            raise ValueError(f"SoundEvent: un «{self.kind}» ({family}) en {self.time:.2f} s no puede ir «{self.level}»; "
                             f"usá uno de {tuple(SOUND_LEVEL_DB[family])} (los de interfaz van por debajo de la voz)")

    @property
    def family(self):
        return sound_family(self.kind)


def peak_sound(time, kind, level=None):
    """Un efecto con su pico medido justo en time (el corte o la palabra): lo de los planes nuevos (M24). level es la
    intensidad según lo que se dice ahí (subtle, medium o strong); sin pedirla, la de su familia."""
    return SoundEvent(time, kind, level, ALIGN_PEAK)


@dataclass
class MixedEffect:
    """Un efecto como quedó en la mezcla: dónde pega, su tipo y familia, su intensidad y cuántos dB quedó su ventana
    de 50 ms más fuerte respecto de las partes fuertes de la voz."""
    time: float
    kind: str
    family: str
    level: str
    above_voice_db: float


@dataclass
class SoundtrackReport:
    """Lo que midió la mezcla: las partes fuertes de la voz (dBFS) y cada efecto contra ellas."""
    voice_reference_dbfs: float
    effects: list = field(default_factory=list)


def levels_db(samples, sample_rate=SAMPLE_RATE):
    """El volumen (dBFS del RMS de todos los canales) en ventanas de LEVEL_WINDOW_SECONDS cada LEVEL_HOP_SECONDS. Un
    sonido más corto que una ventana se mide como si el resto de la ventana fuera silencio."""
    samples = np.asarray(samples, np.float64)
    power = np.square(samples).mean(axis=1) if samples.ndim == 2 else np.square(samples)
    window = max(1, int(LEVEL_WINDOW_SECONDS * sample_rate))
    hop = max(1, int(LEVEL_HOP_SECONDS * sample_rate))
    if len(power) < window:
        power = np.concatenate([power, np.zeros(window - len(power))])
    cumulative = np.concatenate([[0.0], np.cumsum(power)])
    starts = np.arange(0, len(power) - window + 1, hop)
    mean_power = (cumulative[starts + window] - cumulative[starts]) / window
    return 10 * np.log10(mean_power + POWER_EPSILON)


def voice_reference_dbfs(voice, where):
    """Las partes fuertes de la voz: el percentil VOICE_REFERENCE_PERCENTILE de su volumen en ventanas de 50 ms."""
    reference = float(np.percentile(levels_db(voice), VOICE_REFERENCE_PERCENTILE))
    if reference < MIN_VOICE_REFERENCE_DBFS:
        raise ValueError(f"sound.voice_reference_dbfs: no hay voz en «{where}» (sus partes fuertes dan "
                         f"{reference:.0f} dBFS): los efectos se mezclan contra la voz, así que hace falta un video con "
                         f"voz")
    return reference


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
    recorta (un efecto con el pico al principio del reel arranca antes de que empiece). Devuelve la parte que entró."""
    first = max(0, -start)
    begin = max(0, start)
    end = min(len(mix), start + len(effect))
    if end <= begin or first >= len(effect):
        return effect[:0]
    mixed = effect[first:first + end - begin]
    mix[begin:end] += mixed
    return mixed


def extract_voice(video_path):
    result = subprocess.run([FFMPEG, "-v", "error", "-i", video_path, "-vn", "-ac", str(CHANNELS), "-ar", str(SAMPLE_RATE),
                             "-f", "s16le", "-"], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"sound.extract_voice: ffmpeg no pudo leer el audio de «{video_path}»: "
                           f"{result.stderr.decode(errors='replace').strip()}")
    return np.frombuffer(result.stdout, np.int16).reshape(-1, CHANNELS).astype(np.float32) / 32768


def build_soundtrack(video_path, events, output_wav):
    """Tu voz + los efectos, cada uno a su intensidad respecto de la voz y sin pasarse de volumen. Escribe un wav y
    devuelve un SoundtrackReport con lo que midió (el render lo deja al lado del reel, en <reel>.sound.json)."""
    voice = extract_voice(video_path)
    reference = voice_reference_dbfs(voice, video_path)
    mix = voice.copy()
    report = SoundtrackReport(reference)
    for seed, event in enumerate(events):
        raw = SYNTHESIZERS[event.kind](seed)
        target_dbfs = reference + SOUND_LEVEL_DB[event.family][event.level]
        effect = raw * 10 ** ((target_dbfs - levels_db(raw).max()) / 20)
        mixed = mix_effect(mix, effect, effect_start_sample(event, effect))
        above = (levels_db(mixed).max() if len(mixed) else -np.inf) - reference
        report.effects.append(MixedEffect(event.time, event.kind, event.family, event.level, round(float(above), 1)))
    peak = np.abs(mix).max()
    if peak > PEAK_LIMIT:
        mix *= PEAK_LIMIT / peak
    with wave.open(output_wav, "wb") as wav_file:
        wav_file.setnchannels(CHANNELS)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes((mix * 32767).astype(np.int16).tobytes())
    return report
