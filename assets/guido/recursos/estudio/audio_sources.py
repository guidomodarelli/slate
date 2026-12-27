"""Rebuild reusable audio from this library's approved recordings and synthetic gestures."""

import json
from pathlib import Path
import wave

import numpy as np

from .acentos import SAMPLE_RATE, write_samples
from .envio.sonido import design_envelope

LIBRARY = Path(__file__).resolve().parents[1]
CHANNELS = 2
PCM_WIDTH = 2
PCM_LIMIT = 32768
SOUND_FADE = 1300
TRACK_FADE = 950
FLIGHT_FADE = 220
PREVIEW_PEAK = 0.47


def read_pcm(folder):
    (original,) = folder.glob("music-*.wav")
    with wave.open(str(original), "rb") as stream:
        if (stream.getnchannels(), stream.getsampwidth(), stream.getframerate()) != (
            CHANNELS,
            PCM_WIDTH,
            SAMPLE_RATE,
        ):
            raise ValueError(f"Audio · Revisá los canales y la frecuencia de {original.name}.")
        return np.frombuffer(stream.readframes(stream.getnframes()), "<i2").reshape(-1, CHANNELS)


def write_pcm(file, samples):
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("xb") as raw, wave.open(raw, "wb") as output:
        output.setparams((CHANNELS, PCM_WIDTH, SAMPLE_RATE, 0, "NONE", "not compressed"))
        output.writeframes(samples.astype("<i2").tobytes())


def quantize(samples):
    if not np.isfinite(samples).all() or np.max(abs(samples)) >= 1:
        raise ValueError("Audio · Revisá el nivel de los efectos antes de convertir a PCM.")
    return np.rint(samples * (PCM_LIMIT - 1)).astype("<i2")


def level_curve(levels, count):
    """Interpolate the saved envelope on the sample grid."""
    controls = np.asarray(levels)
    if not np.all(np.diff(controls[:, 0]) > 0) or not np.isfinite(controls).all():
        raise ValueError("Audio · Ordená los tiempos de levels.json y verificá cada nivel.")
    return 10 ** (np.interp(np.arange(count) / SAMPLE_RATE, controls[:, 0], controls[:, 1]) / 20)


def under_narration(envelope):
    """Reproduce the seal and takeoff mix independently of the original dialogue."""
    settings = json.loads((LIBRARY / "sonidos/envio/levels.json").read_text(encoding="utf-8"))
    levels = level_curve(settings["levels"], len(envelope))
    samples = envelope.astype(np.float32) / PCM_LIMIT
    samples = (samples * np.float64(settings["input_gain"])).astype(np.float32)
    samples *= np.clip(levels[:, None], 0, 1)
    return (np.clip(samples * settings["output_gain"], -0.98, 0.98) * (PCM_LIMIT - 1)).astype("<i2")


def apply_levels(music):
    """Apply only the saved fader moves, without ever reading a voice track."""
    samples = read_pcm(music)
    gain = level_curve(json.loads((music / "levels.json").read_text(encoding="utf-8")), len(samples))
    adjusted = np.rint(samples * gain[:, None])
    if adjusted.min() < -PCM_LIMIT or adjusted.max() >= PCM_LIMIT:
        raise ValueError("Música · Bajá los niveles de levels.json para evitar saturación.")
    return adjusted


def rebuild(destination):
    """Create dry, timed and flight cues plus the leveled music in a fresh directory."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    sounds = destination / "sonidos"
    write_samples(sounds / "acentos")
    write_pcm(destination / "musica/score.wav", apply_levels(LIBRARY / "musica"))
    envelope, events = design_envelope()
    write_pcm(sounds / "envio/detalle.wav", envelope)
    (sounds / "envio/gestos.json").write_text(
        json.dumps(events, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    accents = under_narration(envelope)
    scenes = json.loads((LIBRARY / "sonidos/gestos.json").read_text(encoding="utf-8"))
    for scene, cue in scenes.items():
        if not scene or Path(scene).name != scene or scene in (".", ".."):
            raise ValueError("Audio · Revisá el identificador de escena en gestos.json.")
        for effect in cue["efectos"]:
            path = Path(effect["archivo"])
            if path.is_absolute() or ".." in path.parts or len(path.parts) != 3 or path.parts[0] != "sonidos":
                raise ValueError(f"Audio · Revisá el destino del efecto de {scene}.")
            count = round(effect["segundos"] * SAMPLE_RATE)
            start = round(effect["inicio_en_escena_s"] * SAMPLE_RATE)
            if scene == "envio":
                clip = accents[start : start + count].astype(np.float32) / PCM_LIMIT
                ramp = np.sin(np.linspace(0, np.pi / 2, FLIGHT_FADE)) ** 2
                clip[:FLIGHT_FADE] *= ramp[:, None]
                clip[-FLIGHT_FADE:] *= ramp[::-1, None]
            else:
                clip = read_pcm(LIBRARY / path.parent / "fuentes")[:count].astype(np.float32) / PCM_LIMIT
                clip[-SOUND_FADE:] *= np.linspace(1, 0, SOUND_FADE)[:, None]
            write_pcm(destination / path, quantize(clip))
            if scene == "envio":
                continue
            clip *= PREVIEW_PEAK / np.max(abs(clip))
            track = np.zeros((round(cue["pista"]["segundos"] * SAMPLE_RATE), CHANNELS))
            portion = track[start : start + len(clip)]
            portion[:] = clip[: len(portion)]
            fade = min(TRACK_FADE, len(portion))
            portion[-fade:] *= np.linspace(1, 0, fade)[:, None]
            write_pcm(destination / "escenas" / scene / path.name, quantize(track))
