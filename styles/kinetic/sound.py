"""Efectos de sonido sintetizados (sin descargar nada): whoosh, golpe grave y click, mezclados con tu voz.

The event time is the measured peak of the effect, even when its attack starts before the first frame.
Use peak_sound(time, kind, level) to place the peak directly on the intended word or gesture.

Qué tan fuerte suena cada efecto (30/11/2026, con «La cocina» v2): se mide contra la voz, no contra el máximo del
archivo. Antes cada tipo tenía un volumen fijo en dBFS; con una voz baja (la de «La cocina», −39 dBFS en sus partes
fuertes) los golpes y los pop quedaban 9 dB por encima de la voz, y al llevar el reel a −14 LUFS subían con ella. Ahora
la ventana de 50 ms más fuerte de cada efecto queda a SOUND_LEVEL_DB de las partes fuertes de la voz (el percentil 90 de
su volumen en ventanas de 50 ms), según su familia y la intensidad que pide el plan (level):
  · los «boom» (golpe grave y whoosh): sutil −12 dB, medio −6 (si no se pide otra), fuerte 0 (tan fuerte como la voz,
    nunca más);
  · los de interfaz o aparición (pop, tick, click, soft_whoosh, chime) van por debajo de la voz: sutil −12 dB (si no
    se pide otra) o medio −6; fuerte no existe para ellos.
Guido: «No siempre todo bajo, no siempre todo alto, no siempre todo sutil, pero no siempre todo intenso. Depende del
video, del contexto, de lo que estás diciendo».

03/12/2026 (Guido: «siento como que le falta algo. Incluso pensaba poner alguna música de fondo»): vuelven muchos
efectos (uno en cada aparición y en cada corte) y los de interfaz suben 6 dB (sutil −12, medio −6), siempre medidos
contra la voz: ninguno suena más fuerte que ella. Y la mezcla puede llevar música de fondo (BackgroundMusic): un tema
debajo de la voz todo el reel, recortado o repetido con un cruce suave, con fundidos, a MUSIC_DEFAULT_LEVEL_DB de las
partes fuertes de la voz mientras hablás y que sube MUSIC_PAUSE_LIFT_DB en las pausas (ducking con la envolvente de la
voz, calculada antes de mezclar: sin sidechain en tiempo real, así no bombea ni llega tarde a la primera sílaba).
"""
import math
import os
import wave
from dataclasses import dataclass, field

import numpy as np

import kinetic_paths  # noqa: F401  (verification/: el contrato del registro de sonido)
from reel_contracts import (SOUND_EFFECT_TIME_KEY, SOUND_FAMILY_ACCENT, SOUND_FAMILY_INTERFACE, SOUND_FAMILY_OF_KIND,
                            SOUND_LEVEL_MEDIUM, SOUND_LEVEL_STRONG, SOUND_LEVEL_SUBTLE, SOUND_LEVEL_WINDOW_SECONDS,
                            SOUND_LEVEL_HOP_SECONDS as LEVEL_HOP_SECONDS, SOUND_OVERLAP_WINDOWS_KEY,
                            SOUND_OVERLAP_DB_KEY, SOUND_OVERLAP_END_KEY, SOUND_OVERLAP_START_KEY)
from thresholds import MUSIC_MAX_ABOVE_VOICE_DB, MUSIC_MAX_PAUSE_ABOVE_VOICE_DB
from reel_contracts import REEL_AUDIO_SAMPLE_RATE
from studio_audio import Dialogue
from studio_voice import CHANNELS, decode_audio

from editorial_lint.constants import PULSE_SAMPLE_SECONDS

SAMPLE_RATE = REEL_AUDIO_SAMPLE_RATE
PULSE_WINDOW_HZ = 50
ATTACK_THRESHOLD = .38
ATTACK_SEPARATION_WINDOWS = 6
PEAK_LIMIT = 0.97
SOUND_KINDS = ("whoosh", "soft_whoosh", "impact", "click", "chime", "pop", "tick")
# dB de la ventana de 50 ms más fuerte del efecto respecto de las partes fuertes de la voz, por familia e intensidad.
# Measured with "La cocina" v2 (30/11/2026): pops at +8.9 dB and impacts at +9 covered the voice. On 03/12/2026 Guido
# felt the -18 dB interface effects were missing ("le falta algo"): they go up 6 dB (subtle -12, medium -6), still under
# the voice. A strong "boom" is the ceiling: as loud as the voice, never louder (the verifier checks it).
SOUND_LEVEL_DB = {
    SOUND_FAMILY_ACCENT: {SOUND_LEVEL_SUBTLE: -12.0, SOUND_LEVEL_MEDIUM: -6.0, SOUND_LEVEL_STRONG: 0.0},
    SOUND_FAMILY_INTERFACE: {SOUND_LEVEL_SUBTLE: -12.0, SOUND_LEVEL_MEDIUM: -6.0},
}
DEFAULT_SOUND_LEVEL = {SOUND_FAMILY_ACCENT: SOUND_LEVEL_MEDIUM, SOUND_FAMILY_INTERFACE: SOUND_LEVEL_SUBTLE}
CHIME_NOTES_HZ = (1046.5, 1318.5, 1568.0, 2093.0)
CHIME_NOTE_SECONDS = 0.075
# La envolvente es el volumen eficaz (RMS) en una ventana centrada de 10 ms: sigue la forma del whoosh sin saltar con
# el ruido y corre un transitorio (un click) a lo sumo medio ventana, 5 ms (un octavo de cuadro a 25 cps).
ENVELOPE_WINDOW_SECONDS = 0.01
# El volumen con que se compara un efecto con la voz: el RMS en ventanas de 50 ms (lo que dura un golpe o una sílaba
# fuerte), cada 10 ms. Las partes fuertes de la voz son el percentil 90 de esas ventanas: en un reel cortado la voz
# ocupa casi todo el tiempo, así que el 90 cae en lo que se dice fuerte y no en los silencios.
LEVEL_WINDOW_SECONDS = SOUND_LEVEL_WINDOW_SECONDS
# Editorial triage, not a prediction of intelligibility. Ignore quiet tails and a single grazing window.
SPEECH_HEADROOM_DB = 3.
AUDIBLE_EFFECT_BELOW_REFERENCE_DB = 20.
MIN_OVERLAP_WINDOWS = 2
VOICE_REFERENCE_PERCENTILE = 90
# Por debajo de esto no hay voz contra la cual medir (un silencio digital da −120)
MIN_VOICE_REFERENCE_DBFS = -70.0
# In a piece without a voice, the sound of the take counts from here: a quiet room recorded with a phone stays below.
MIN_TAKE_SOUND_DBFS = -50.0
# A brief sound of the action (a knock, a click) counts from here even if the rest is quiet; a rustle stays below.
MIN_BRIEF_SOUND_DBFS = -35.0
POWER_EPSILON = 1e-12

# Background music (Guido, 03/12/2026). While the voice sounds the music's loud parts sit MUSIC_DEFAULT_LEVEL_DB under
# the loud parts of the voice (broadcast practice keeps music 15 to 25 dB under dialogue; -20 is in the middle and
# leaves 5 dB to the verifier's limit, MUSIC_MAX_ABOVE_VOICE_DB). In the pauses it rises MUSIC_PAUSE_LIFT_DB, a little,
# so the silence between phrases does not feel empty without the music jumping up.
MUSIC_DEFAULT_LEVEL_DB = -20.0
MUSIC_PAUSE_LIFT_DB = 5.0
# A 50 ms window is voice when it is at most this far under the loud parts of the voice (breaths and room tone are
# 30 dB or more under them in the cut takes).
VOICE_ACTIVITY_BELOW_REFERENCE_DB = 25.0
# Gaps between words shorter than this are not pauses (the music would pump on every word); the music starts going down
# this long before a word (the envelope is computed before mixing, so it can look ahead).
MUSIC_PAUSE_MIN_SECONDS = 0.35
MUSIC_DUCK_LOOKAHEAD_SECONDS = 0.08
# How fast the music goes down when the voice comes back and up when it stops (one-pole time constants).
MUSIC_DUCK_ATTACK_SECONDS = 0.05
MUSIC_DUCK_RELEASE_SECONDS = 0.25
MUSIC_FADE_IN_SECONDS = 1.0
MUSIC_FADE_OUT_SECONDS = 2.0
# A track shorter than the reel repeats with an equal-power crossfade this long.
MUSIC_LOOP_CROSSFADE_SECONDS = 1.5
# Duck short effects on the first syllable and gradually restore them in speech pauses.
EFFECT_DUCK_DB = -6.0
EFFECT_DUCK_LOOKAHEAD_SECONDS = .02
EFFECT_DUCK_ATTACK_SECONDS = .01
EFFECT_DUCK_RELEASE_SECONDS = .18


def sound_family(kind):
    """La familia de un tipo de efecto: SOUND_FAMILY_ACCENT (los «boom») o SOUND_FAMILY_INTERFACE."""
    if kind not in SOUND_FAMILY_OF_KIND:
        raise ValueError(f"sound.sound_family: tipo «{kind}» desconocido; usá uno de {SOUND_KINDS}")
    return SOUND_FAMILY_OF_KIND[kind]


@dataclass
class SoundEvent:
    """An effect whose envelope peaks at time. The family supplies the default level."""
    time: float
    kind: str
    level: str = None
    gesture: str | None = field(default=None, kw_only=True)
    manual: bool = field(default=False, kw_only=True)

    def __post_init__(self):
        if self.kind not in SOUND_KINDS:
            raise ValueError(f"SoundEvent: tipo «{self.kind}» desconocido; usá uno de {SOUND_KINDS}")
        family = sound_family(self.kind)
        if self.level is None:
            self.level = DEFAULT_SOUND_LEVEL[family]
        if self.level not in SOUND_LEVEL_DB[family]:
            raise ValueError(f"SoundEvent: un «{self.kind}» ({family}) en {self.time:.2f} s no puede ir «{self.level}»; "
                             f"usá uno de {tuple(SOUND_LEVEL_DB[family])} (los de interfaz van por debajo de la voz)")

    def synthesize(self, seed):
        """Return the stereo waveform before peak alignment and voice normalization."""
        return SYNTHESIZERS[self.kind](seed)

    @property
    def family(self):
        return sound_family(self.kind)


def peak_sound(time, kind, level=None):
    """Create a plan cue at the measured peak of its effect."""
    return SoundEvent(time, kind, level)


@dataclass
class MixedEffect:
    """Un efecto como quedó en la mezcla: dónde pega, su tipo y familia, su intensidad y cuántos dB quedó su ventana
    de 50 ms más fuerte respecto de las partes fuertes de la voz."""
    time: float
    kind: str
    family: str
    level: str
    above_voice_db: float
    gesture: str | None = None


@dataclass
class BackgroundMusic:
    """A track that plays under the voice for the whole reel. level_db is where its loud parts sit, while the voice
    sounds, relative to the loud parts of the voice (negative: under it); in the pauses it rises MUSIC_PAUSE_LIFT_DB."""
    path: str
    level_db: float = MUSIC_DEFAULT_LEVEL_DB

    def __post_init__(self):
        if self.level_db > MUSIC_MAX_ABOVE_VOICE_DB:
            raise ValueError(f"BackgroundMusic: la música «{os.path.basename(self.path)}» a {self.level_db:+g} dB de la "
                             f"voz taparía lo que decís; usá {MUSIC_MAX_ABOVE_VOICE_DB:g} dB o menos (por defecto, "
                             f"{MUSIC_DEFAULT_LEVEL_DB:g})")


@dataclass
class MixedMusic:
    """The music as it ended in the mix: its file name, how long it plays, the level the plan asked for and what was
    measured against the loud parts of the voice while the voice sounds and in the pauses (None if there are none)."""
    file: str
    duration: float
    level_db: float
    above_voice_db: float
    pause_above_voice_db: float = None
    opening_pulse: dict = None


@dataclass
class SoundtrackReport:
    """Lo que midió la mezcla: las partes fuertes de la voz (dBFS), cada efecto contra ellas y la música, si hay."""
    voice_reference_dbfs: float
    effects: list = field(default_factory=list)
    music: MixedMusic = None
    speech_overlaps: list = field(default_factory=list)
    voice_record: dict = field(default_factory=dict)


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
    """Align the peak of this waveform to the requested instant, to the nearest sample."""
    return int(round((event.time - envelope_peak_seconds(effect)) * SAMPLE_RATE))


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


def opening_pulse(samples):
    """Count distinct spectral attacks relative to the track's own loud frames, before ducking."""
    size = SAMPLE_RATE // PULSE_WINDOW_HZ
    section = samples[:SAMPLE_RATE * PULSE_SAMPLE_SECONDS]
    count = len(section) // size
    if not count:
        return {"first": 0., "rate": 0.}
    frames = section[:count*size].reshape(count, size, -1)
    spectrum = np.abs(np.fft.rfft(frames * np.hanning(size)[None, :, None], axis=1)).mean(axis=2)
    reference = np.percentile(np.linalg.norm(spectrum, axis=1), 95)
    flux = np.linalg.norm(np.maximum(0, np.diff(spectrum, axis=0, prepend=0.)), axis=1)
    attacks = []
    for index in np.flatnonzero(flux > max(reference, 1e-8) * ATTACK_THRESHOLD):
        if not attacks or index - attacks[-1] >= ATTACK_SEPARATION_WINDOWS:
            attacks.append(int(index))
    seconds = count / PULSE_WINDOW_HZ
    return {"first": attacks[0] / PULSE_WINDOW_HZ if attacks else seconds, "rate": len(attacks) / seconds}


def fit_music(music, length):
    """The track cut to length samples or, if it is shorter, repeated with an equal-power crossfade of
    MUSIC_LOOP_CROSSFADE_SECONDS (half the track at most) so the seam is not heard."""
    if len(music) >= length:
        return music[:length].copy()
    crossfade = min(int(MUSIC_LOOP_CROSSFADE_SECONDS * SAMPLE_RATE), len(music) // 2)
    if crossfade == 0:
        return np.tile(music, (length // max(1, len(music)) + 1, 1))[:length]
    ramp = np.linspace(0, np.pi / 2, crossfade, dtype=np.float32)[:, None]
    fade_out, fade_in = np.cos(ramp), np.sin(ramp)
    seam = music[-crossfade:] * fade_out + music[:crossfade] * fade_in
    pieces, total = [music[:-crossfade]], len(music) - crossfade
    while total < length:
        pieces += [seam, music[crossfade:-crossfade]]
        total += len(music) - crossfade
    pieces.append(music[-crossfade:])
    return np.concatenate(pieces)[:length]


def voice_activity(voice, reference, rests=()):
    """Per LEVEL_HOP_SECONDS window (the ones of levels_db): True where the voice sounds. A window is voice when it is at
    most VOICE_ACTIVITY_BELOW_REFERENCE_DB under the loud parts of the voice; a gap shorter than MUSIC_PAUSE_MIN_SECONDS
    between words is still voice."""
    active = levels_db(voice) > reference - VOICE_ACTIVITY_BELOW_REFERENCE_DB
    # Hold only the directed windows. A section change elsewhere still lifts the bed.
    for rest in rests:
        active[math.floor(rest.start / LEVEL_HOP_SECONDS):math.ceil(rest.end / LEVEL_HOP_SECONDS)] = True
    shortest_pause = int(round(MUSIC_PAUSE_MIN_SECONDS / LEVEL_HOP_SECONDS))
    edges = np.flatnonzero(np.diff(np.concatenate([[1], active.astype(np.int8), [1]])))
    for start, end in zip(edges[::2], edges[1::2]):   # each run of silence: [start, end)
        if end - start < shortest_pause and start > 0 and end < len(active):
            active[start:end] = True
    return active


def _gain_envelope(active, speech_db, pause_db, lookahead_seconds, attack_seconds, release_seconds):
    """Compute gain in dB at the center of each speech window once per track."""
    lookahead = int(round(lookahead_seconds / LEVEL_HOP_SECONDS))
    ahead = active.copy()
    for shift in range(1, lookahead + 1):
        ahead[:-shift] |= active[shift:]
    target = np.where(ahead, speech_db, pause_db)
    attack = 1 - math.exp(-LEVEL_HOP_SECONDS / attack_seconds)
    release = 1 - math.exp(-LEVEL_HOP_SECONDS / release_seconds)
    smoothed = np.empty_like(target)
    state = target[0]
    for index, value in enumerate(target):
        state += (attack if value < state else release) * (value - state)
        smoothed[index] = state
    window_centers = np.arange(len(smoothed)) * LEVEL_HOP_SECONDS + LEVEL_WINDOW_SECONDS / 2
    return window_centers, smoothed


def _gain_samples(envelope, start, length):
    """Interpolate only the requested samples, including effects whose attack starts before frame zero."""
    sample_times = np.arange(start, start + length) / SAMPLE_RATE
    return (10 ** (np.interp(sample_times, *envelope) / 20)).astype(np.float32)[:, None]


def ducking_gain(active, length):
    """Keep the requested music level during speech and lift it slightly in pauses."""
    envelope = _gain_envelope(active, 0.0, MUSIC_PAUSE_LIFT_DB, MUSIC_DUCK_LOOKAHEAD_SECONDS,
                              MUSIC_DUCK_ATTACK_SECONDS, MUSIC_DUCK_RELEASE_SECONDS)
    return _gain_samples(envelope, 0, length)


def _fades(length):
    """Fade in and fade out of the music (linear), each at most half the reel."""
    envelope = np.ones(length, np.float32)
    fade_in = min(int(MUSIC_FADE_IN_SECONDS * SAMPLE_RATE), length // 2)
    fade_out = min(int(MUSIC_FADE_OUT_SECONDS * SAMPLE_RATE), length // 2)
    if fade_in:
        envelope[:fade_in] = np.linspace(0, 1, fade_in, dtype=np.float32)
    if fade_out:
        envelope[length - fade_out:] = np.linspace(1, 0, fade_out, dtype=np.float32)
    return envelope[:, None]


def _loud_parts_db(levels, where):
    """The loud parts (VOICE_REFERENCE_PERCENTILE) of the 50 ms windows marked in where, or None if there are none."""
    return float(np.percentile(levels[where], VOICE_REFERENCE_PERCENTILE)) if where.any() else None


def music_bed(music, voice, reference, level_db, where, rests=()):
    """The music ready to add to the voice: fitted to its length, ducked under it, with its fades and with its loud parts
    at level_db from the loud parts of the voice while the voice sounds. If the music is silent all the time the voice
    sounds (an intro that starts playing in a later pause), its own loud parts inside the reel are the reference
    instead, so it is not raised tens of dB. Either way the gain never leaves the music's loud parts in the pauses above
    MUSIC_MAX_PAUSE_ABOVE_VOICE_DB from the voice. Returns (samples, dB above the voice while it sounds, dB above the
    voice in the pauses or None)."""
    if len(music) == 0 or levels_db(music).max() < MIN_VOICE_REFERENCE_DBFS:
        raise ValueError(f"sound.music_bed: la música «{where}» no tiene sonido (o ffmpeg no encontró su audio)")
    active = voice_activity(voice, reference)
    control = voice_activity(voice, reference, rests) if rests else active
    bed = fit_music(music, len(voice)) * ducking_gain(control, len(voice)) * _fades(len(voice))
    levels = levels_db(bed)
    audible = levels >= MIN_VOICE_REFERENCE_DBFS
    if not audible.any():
        raise ValueError(f"sound.music_bed: la música «{where}» no suena dentro del reel (lo que tiene de sonido queda "
                         f"después de los {len(voice) / SAMPLE_RATE:.1f} s que dura el video); usá un tema que suene "
                         f"desde el principio")
    while_talking = _loud_parts_db(levels, active)
    if while_talking is None or while_talking < MIN_VOICE_REFERENCE_DBFS:
        while_talking = _loud_parts_db(levels, audible)
    gain_db = reference + level_db - while_talking
    in_pauses = _loud_parts_db(levels, ~active)
    if in_pauses is not None:
        gain_db = min(gain_db, reference + MUSIC_MAX_PAUSE_ABOVE_VOICE_DB - in_pauses)
    bed *= np.float32(10 ** (gain_db / 20))
    levels = levels_db(bed)
    above = _loud_parts_db(levels, active) - reference
    in_pauses = _loud_parts_db(levels, ~active)
    return bed, round(above, 1), None if in_pauses is None else round(in_pauses - reference, 1)


def silent_mix(take, music, level_db, length, music_name="la música"):
    """The sound of a piece without a voice, length samples long: (samples, MixedMusic or None).

    The music leads on its own. With an explicit level_db the sound of the take stays and the music goes under it, as it
    does under a voice. Without music, the take is heard. A take that only has room noise (MIN_TAKE_SOUND_DBFS) counts as
    mute: bringing it to the usual volume would only raise the hiss."""
    sound = np.zeros((length, CHANNELS), np.float32)
    if take is not None:
        sound[:min(length, len(take))] = take[:length]
    levels = levels_db(sound)
    reference = float(np.percentile(levels, VOICE_REFERENCE_PERCENTILE))
    if reference < MIN_TAKE_SOUND_DBFS and levels.max() >= MIN_BRIEF_SOUND_DBFS:
        reference = float(np.percentile(levels[levels >= MIN_TAKE_SOUND_DBFS], VOICE_REFERENCE_PERCENTILE))
    if reference < MIN_TAKE_SOUND_DBFS:
        sound[:] = 0
    if music is None:
        return sound, None
    seconds = round(length / SAMPLE_RATE, 3)
    if level_db is not None and sound.any():
        bed, above, in_pauses = music_bed(music, sound, reference, level_db, music_name)
        return sound + bed, MixedMusic(music_name, seconds, level_db, above, in_pauses)
    if len(music) == 0 or levels_db(music).max() < MIN_VOICE_REFERENCE_DBFS:
        raise ValueError(f"sound.silent_mix: la música «{music_name}» no tiene sonido")
    return fit_music(music, length) * _fades(length), MixedMusic(music_name, seconds, level_db, None)


def build_silent_soundtrack(take_path, seconds, output_wav, music_path=None, level_db=None):
    """Write the wav of a piece without a voice and return its SoundtrackReport. take_path is None for a mute take."""
    take = decode_audio(take_path, "sound.build_silent_soundtrack") if take_path else None
    music = decode_audio(music_path, "sound.build_silent_soundtrack") if music_path else None
    mix, record = silent_mix(take, music, level_db, round(seconds * SAMPLE_RATE), os.path.basename(music_path or ""))
    _write_mix(mix, output_wav)
    return SoundtrackReport(None, music=record)


def _speech_overlaps(voice, effects, reference):
    """Locate the worst simultaneous level per run. Never bridge gaps as the music ducking envelope does."""
    speech_db = levels_db(voice)
    effects_db = levels_db(effects)
    balance = effects_db - speech_db
    candidates = np.flatnonzero((speech_db >= reference - VOICE_ACTIVITY_BELOW_REFERENCE_DB)
                                & (effects_db >= reference - AUDIBLE_EFFECT_BELOW_REFERENCE_DB)
                                & (balance >= -SPEECH_HEADROOM_DB))
    for run in np.split(candidates, np.flatnonzero(np.diff(candidates) > 1) + 1):
        if len(run) < MIN_OVERLAP_WINDOWS:
            continue
        peak = run[np.argmax(balance[run])]
        yield {SOUND_EFFECT_TIME_KEY: round(float(peak) * LEVEL_HOP_SECONDS + LEVEL_WINDOW_SECONDS / 2, 3),
               SOUND_OVERLAP_DB_KEY: round(float(balance[peak]), 1),
               SOUND_OVERLAP_WINDOWS_KEY: [round(float(value), 1) for value in balance[run]],
               SOUND_OVERLAP_START_KEY: round(float(run[0]) * LEVEL_HOP_SECONDS, 3),
               SOUND_OVERLAP_END_KEY: round(float(run[-1]) * LEVEL_HOP_SECONDS + LEVEL_WINDOW_SECONDS, 3)}


def build_soundtrack(dialogue: Dialogue, events, output_wav, music=None, *, duck_effects=False, rests=()):
    """Mix only the samples that passed preparation. The mixer cannot open a source video for speech."""
    if not isinstance(dialogue, Dialogue):
        raise ValueError("Voz · La mezcla requiere la pista preparada. Usá prepare_voice antes de agregar música y efectos.")
    dialogue.require_ready()
    voice = dialogue.samples
    reference = voice_reference_dbfs(voice, dialogue.label)
    mix = voice.copy()
    report = SoundtrackReport(reference, voice_record=dialogue.record())
    effect_gain = None
    # Effects recover up to the planned level between words without changing the voice track.
    if duck_effects and events:
        effect_gain = _gain_envelope(voice_activity(voice, reference), EFFECT_DUCK_DB, 0.0,
                                     EFFECT_DUCK_LOOKAHEAD_SECONDS, EFFECT_DUCK_ATTACK_SECONDS,
                                     EFFECT_DUCK_RELEASE_SECONDS)
    if music is not None:
        track = decode_audio(music.path, "sound.build_soundtrack")
        bed, above, in_pauses = music_bed(track, voice, reference,
                                          music.level_db, music.path, rests)
        mix += bed
        report.music = MixedMusic(os.path.basename(music.path), round(len(voice) / SAMPLE_RATE, 3), music.level_db,
                                  above, in_pauses, opening_pulse(track[:len(voice)]))
    # The sum is what reaches the listener. Keep it separate until after ducking, without music or speech.
    effects_bus = np.zeros_like(voice) if events else None
    for seed, event in enumerate(events):
        raw = event.synthesize(seed)
        target_dbfs = reference + SOUND_LEVEL_DB[event.family][event.level]
        effect = raw * 10 ** ((target_dbfs - levels_db(raw).max()) / 20)
        start = effect_start_sample(event, effect)
        if effect_gain is not None:
            effect *= _gain_samples(effect_gain, start, len(effect))
        mixed = mix_effect(effects_bus, effect, start)
        above = (levels_db(mixed).max() if len(mixed) else -np.inf) - reference
        report.effects.append(MixedEffect(event.time, event.kind, event.family, event.level, round(float(above), 1), event.gesture))
    if effects_bus is not None:
        report.speech_overlaps = list(_speech_overlaps(voice, effects_bus, reference))
        mix += effects_bus
    _write_mix(mix, output_wav)
    return report


def _write_mix(mix, output_wav):
    peak = np.abs(mix).max()
    if peak > PEAK_LIMIT:
        mix *= PEAK_LIMIT / peak
    with wave.open(os.fspath(output_wav), "wb") as wav_file:
        wav_file.setnchannels(CHANNELS)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes((mix * 32767).astype(np.int16).tobytes())
