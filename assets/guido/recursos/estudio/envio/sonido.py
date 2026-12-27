"""Sincroniza el sonido de estudio y los acentos originales de Kinetic con el avance elegido."""

from pathlib import Path
import json
import wave
import numpy as np

sources = Path(__file__).resolve().parents[2] / "sonidos/envio/fuentes"
SAMPLE_RATE = 48000


def native(name):
    """Las capas de síntesis se conservan en PCM flotante sin normalizar."""
    return np.load(sources / (name + ".npy"), allow_pickle=False)


def take(duration):
    (source,) = sources.glob("music-" + duration + "s-*.wav")
    assert source.with_suffix(".dat").stat().st_size > 1024
    with wave.open(str(source)) as track:
        assert track.getframerate() == SAMPLE_RATE and track.getnchannels() == 2
        return np.frombuffer(track.readframes(track.getnframes()), "<i2").reshape(-1, 2) / 32768


def section(track, begin, end):
    return track[round(begin * SAMPLE_RATE) : round(end * SAMPLE_RATE)]


def design(clip, speed=1):
    samples = np.arange(0, len(clip) - 1, speed)
    output = np.column_stack([np.interp(samples, np.arange(len(clip)), clip[:, channel]) for channel in (0, 1)])
    envelope = np.linspace(0, 1, len(output))
    output *= np.clip(np.minimum(envelope * 15, (1 - envelope) * 10), 0, 1)[:, None]
    return output


def design_envelope():
    """Rebuild the full envelope cue from individual stems and return the editable timing sheet."""
    mix = np.zeros((SAMPLE_RATE * 3, 2))
    events = []

    def place(label, source, at, level, pan=0, speed=1, anchor=None):
        clip = design(source, speed)
        peak = np.abs(clip).max()
        assert peak > 0
        clip = np.tanh(clip / peak * 1.39)
        clip *= level / np.abs(clip).max()
        balance = np.linspace(*pan, len(clip)) if isinstance(pan, tuple) else np.full(len(clip), pan)
        clip *= np.sqrt(np.column_stack([1 - balance, 1 + balance]))
        center = (
            round(anchor * SAMPLE_RATE / speed) if anchor is not None else np.argmax(np.abs(clip).max(axis=1))
        )
        start = round(at * SAMPLE_RATE) - center
        stop = start + len(clip)
        mix[max(0, start) : min(len(mix), stop)] += clip[max(0, -start) : len(clip) - max(0, stop - len(mix))]
        events.append(dict(gesto=label, segundo=at, volumen=level, velocidad=speed))

    paper = take("1.8")
    release = take("3")
    flight = take("1.5")
    place("Lacre", section(release, 0.373, 0.687), 0.126, 0.55, speed=1.02)
    place("Apoyo del sello", native("apoyo"), 0.128, 0.18, speed=1.52, anchor=0.021)
    place("Clic", native("clic"), 0.137, 0.09, speed=0.77)
    place("Apertura", section(paper, 0.27, 0.638), 0.317, 0.34, speed=1.1)
    place("Roce de la hoja", section(flight, 0.103, 0.589), 0.474, 0.192, pan=(0.12, -0.23), speed=1.36)
    place("Esquina derecha", section(paper, 1.159, 1.319), 0.668, 0.207, pan=0.24, speed=1.04)
    place("Esquina izquierda", section(paper, 1.305, 1.469), 0.811, 0.25, pan=-0.2, speed=0.91)
    place("Arista", section(paper, 0.53, 0.857), 1.018, 0.073, speed=1.17)
    place("Doblez de la punta", section(paper, 1.209, 1.657), 1.199, 0.41, pan=(-0.16, 0.12), speed=1.38)
    place("Giro", native("giro"), 1.536, 0.071, speed=1.08)
    place("Apertura de alas", section(release, 0.616, 0.948), 1.604, 0.245, speed=0.92)
    place("Segundo pliegue de alas", section(paper, 0.272, 0.535), 1.742, 0.31, pan=0.1, speed=0.87)
    place("Planeo", native("planeo"), 2.004, 0.045, pan=(0.18, -0.18), speed=0.82)
    place("Vuelo", section(flight, 0.071, 1.091), 2.592, 0.41, pan=(-0.30, 0.66), speed=0.985)
    place("Paso de cámara", native("aire"), 2.622, 0.173, pan=(-0.12, 0.16), speed=0.858)
    place("Aire grave", native("grave"), 2.576, 0.12, speed=0.975, anchor=0.017)
    # Reflexiones cortas y discretas para unir los materiales en el mismo espacio.
    dry = mix.copy()
    for delay, gain in ((0.013, 0.09), (0.024, 0.071), (0.044, 0.048), (0.071, 0.032), (0.103, 0.025)):
        offset = round(delay * SAMPLE_RATE)
        mix[offset:] += dry[:-offset, ::-1] * gain
    mix[:540] *= np.linspace(0, 1, 540)[:, None]
    mix[-2800:] *= np.linspace(1, 0, 2800)[:, None]
    mix = 0.828 * np.tanh(2.24 * mix)
    return (mix * 32767).astype("<i2"), events


if __name__ == "__main__":
    folder = Path(__file__).resolve().parent / "pruebas"
    folder.mkdir(exist_ok=True)
    samples, events = design_envelope()
    with (folder / "envio.wav").open("xb") as file, wave.open(file, "wb") as output:
        output.setparams((2, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        output.writeframes(samples.tobytes())
    with (folder / "gestos.json").open("x", encoding="utf-8") as cues:
        json.dump(events, cues, ensure_ascii=False, indent=2)
        cues.write("\n")
