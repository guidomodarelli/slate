"""Reductores de ruido de FFmpeg para la voz (S1): cuáles hay, con qué parámetros y cómo se corren.

Todos se aplican al audio entero del crudo, antes de bajar respiraciones y pausas, y devuelven float32 (muestras ×
canales) a la frecuencia del crudo:
- **afftdn_muestra:** `afftdn` aprendiendo el ruido de la pausa más larga del crudo (`sample_noise`). La pausa se pone
  adelante, se aprende ahí y después se saca, así todo el audio se limpia con el mismo perfil.
- **anlmdn** (medias no locales) y **afwtdn** (ondículas): sin perfil, con la fuerza de cut_settings.
- **arnndn** (RNNoise, una red neuronal): necesita el modelo `std.rnnn` fuera del repo (ver arnndn_model_path).
  ffmpeg se corre parado en la carpeta del modelo, porque en Windows la «C:» de la ruta rompe la sintaxis del filtro.
"""
import hashlib
import os
import subprocess
from dataclasses import dataclass

import numpy as np

import cutting_paths  # noqa: F401
from cut_settings import (AFFTDN_NOISE_REDUCTION_DB, AFWTDN_SIGMA, ANLMDN_STRENGTH, ARNNDN_MODEL_FILENAME,  # noqa: E402
                          ARNNDN_MODEL_FOLDER, ARNNDN_MODEL_SHA256, ARNNDN_MODEL_VARIABLE, DELAY_PROBE_SECONDS,
                          MAX_DENOISER_DELAY_SECONDS, MIN_DELAY_PROBE_SECONDS, MIN_NOISE_SAMPLE_SECONDS)
from thresholds import ENERGY_WINDOW_SECONDS, FFMPEG  # noqa: E402

RAW_AUDIO_FORMAT = "f32le"
ARNNDN_PREFIX = "arnndn"
INSTALL_COMMAND = "python cutting/install_models.py"
ERROR_PREVIEW_CHARACTERS = 400
HASH_CHUNK_BYTES = 1 << 20


class DenoiserError(RuntimeError):
    """El reductor de ruido no se pudo correr (falta el modelo, o ffmpeg falló): el mensaje dice qué hacer."""


@dataclass(frozen=True)
class Denoiser:
    name: str
    description: str
    mix: float = 1.0


DENOISERS = {
    "afftdn_muestra": Denoiser("afftdn_muestra", f"afftdn con el ruido aprendido en la pausa más larga, -{AFFTDN_NOISE_REDUCTION_DB} dB"),
    "anlmdn": Denoiser("anlmdn", f"anlmdn (medias no locales), fuerza {ANLMDN_STRENGTH}"),
    "afwtdn": Denoiser("afwtdn", f"afwtdn (ondículas), sigma {AFWTDN_SIGMA}"),
    "arnndn": Denoiser("arnndn", "arnndn (RNNoise), todo limpio"),
    "arnndn_70": Denoiser("arnndn_70", "arnndn (RNNoise), 70 % limpio y 30 % original", mix=0.7),
    "arnndn_50": Denoiser("arnndn_50", "arnndn (RNNoise), mitad y mitad", mix=0.5),
}


def arnndn_model_path():
    """Dónde está el modelo de RNNoise: la variable SLATE_ARNNDN_MODEL o ~/.slate/models/arnndn/std.rnnn."""
    default = os.path.join(os.path.expanduser(ARNNDN_MODEL_FOLDER), ARNNDN_MODEL_FILENAME)
    return os.environ.get(ARNNDN_MODEL_VARIABLE) or os.path.normpath(default)


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as model_file:
        for chunk in iter(lambda: model_file.read(HASH_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_arnndn_model(path=None):
    """La ruta del modelo si está y es el esperado. DenoiserError si falta o si su sha256 no coincide."""
    # Absoluta: ffmpeg corre en la carpeta del modelo, y con «SLATE_ARNNDN_MODEL=std.rnnn» esa carpeta quedaba vacía
    path = os.path.abspath(path or arnndn_model_path())
    if not os.path.isfile(path):
        raise DenoiserError(f"arnndn necesita el modelo «{ARNNDN_MODEL_FILENAME}» en «{path}» (o la variable "
                            f"{ARNNDN_MODEL_VARIABLE}): instalalo una vez con {INSTALL_COMMAND}")
    actual = sha256_of(path)
    if actual != ARNNDN_MODEL_SHA256:
        raise DenoiserError(f"el modelo «{path}» no es el esperado (sha256 {actual[:12]}…, se esperaba "
                            f"{ARNNDN_MODEL_SHA256[:12]}…): reinstalalo con {INSTALL_COMMAND} --force")
    return path


def longest_quiet_pause(plan):
    """(inicio, fin) en segundos de la pausa más larga sin voz ni respiraciones, o None si ninguna llega al mínimo."""
    quiet = plan.quiet_windows()
    edges = np.flatnonzero(np.diff(np.concatenate([[0], quiet.astype(np.int8), [0]])))
    runs = sorted(zip(edges[::2], edges[1::2]), key=lambda run: run[1] - run[0], reverse=True)
    if not runs or (runs[0][1] - runs[0][0]) * ENERGY_WINDOW_SECONDS < MIN_NOISE_SAMPLE_SECONDS:
        return None
    return runs[0][0] * ENERGY_WINDOW_SECONDS, runs[0][1] * ENERGY_WINDOW_SECONDS


def _filter_graph(denoiser, media, plan):
    """(filter_complex, carpeta donde correr ffmpeg)."""
    source = f"[0:{media.audio_index}]"
    if denoiser.name == "afftdn_muestra":
        pause = longest_quiet_pause(plan)
        if pause is None:
            raise DenoiserError("afftdn_muestra necesita una pausa sin voz de al menos "
                                f"{MIN_NOISE_SAMPLE_SECONDS:.1f} s en el crudo para aprender el ruido")
        start, end = pause
        length = end - start
        return (f"{source}asplit=2[profile][main];[profile]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS[noise];"
                f"[main]asetpts=PTS-STARTPTS[all];[noise][all]concat=n=2:v=0:a=1,"
                f"asendcmd=c='0.0 afftdn sn start\\;{length:.3f} afftdn sn stop',"
                f"afftdn=nr={AFFTDN_NOISE_REDUCTION_DB}:tn=0,atrim=start={length:.3f},asetpts=PTS-STARTPTS[out]"), None
    if denoiser.name == "anlmdn":
        return f"{source}anlmdn=s={ANLMDN_STRENGTH}[out]", None
    if denoiser.name == "afwtdn":
        return f"{source}afwtdn=sigma={AFWTDN_SIGMA}[out]", None
    if denoiser.name.startswith(ARNNDN_PREFIX):
        model = check_arnndn_model()
        return f"{source}arnndn=m={os.path.basename(model)}:mix={denoiser.mix}[out]", os.path.dirname(model)
    raise DenoiserError(f"no conozco el reductor de ruido «{denoiser.name}» (hay: {', '.join(DENOISERS)})")


def estimate_delay(reference, processed, sample_rate):
    """Cuántas muestras llega tarde processed respecto de reference (mono), medido por correlación cruzada en el
    segundo más fuerte del audio. anlmdn, por ejemplo, entrega la voz 8 ms tarde: sin corregirlo, los fundidos de
    las pausas caerían corridos y el audio se adelantaría al video."""
    length = min(len(reference), len(processed))
    # La ventana deja lugar para correrse search muestras a cada lado: con un audio corto (de 0,1 a 1,1 s) la ventana
    # de siempre no entraba y el rango donde buscar el pedazo más fuerte quedaba vacío. Si el audio es muy corto, se
    # busca menos lejos antes que no medir.
    minimum = int(MIN_DELAY_PROBE_SECONDS * sample_rate)
    search = min(int(MAX_DENOISER_DELAY_SECONDS * sample_rate), max(0, (length - minimum) // 2))
    window = min(int(DELAY_PROBE_SECONDS * sample_rate), length - 2 * search)
    if search == 0 or window < minimum:
        return 0
    cumulative = np.concatenate([[0.0], np.cumsum(reference[:length].astype(np.float64) ** 2)])
    energy = cumulative[window:] - cumulative[:-window]
    start = int(np.argmax(energy[search:len(energy) - search])) + search
    ref = reference[start:start + window].astype(np.float64)
    proc = processed[start - search:start + window + search].astype(np.float64)
    size = int(2 ** np.ceil(np.log2(len(proc) + len(ref))))
    correlation = np.fft.irfft(np.fft.rfft(proc, size) * np.conj(np.fft.rfft(ref, size)), size)[:2 * search + 1]
    return int(np.argmax(correlation)) - search


def align(processed, delay, length):
    """processed corrido delay muestras hacia atrás (o adelante), con el largo del original."""
    shifted = processed[delay:] if delay >= 0 else np.concatenate([np.zeros((-delay,) + processed.shape[1:], processed.dtype), processed])
    if len(shifted) >= length:
        return shifted[:length]
    return np.concatenate([shifted, np.zeros((length - len(shifted),) + processed.shape[1:], processed.dtype)])


def read_denoised(media, name, plan, prefilter=None, reference=None):
    """El audio entero del crudo pasado por el reductor name (o solo por prefilter, si name es None). Con reference
    (el audio original), lo devuelve alineado con él y del mismo largo."""
    if name is None:
        graph, folder = f"[0:{media.audio_index}]{prefilter or 'anull'}[out]", None
    else:
        graph, folder = _filter_graph(DENOISERS[name] if name in DENOISERS else Denoiser(name, name), media, plan)
        if prefilter:
            graph = graph.replace(f"[0:{media.audio_index}]", f"[0:{media.audio_index}]{prefilter},", 1)
    result = subprocess.run([FFMPEG, "-v", "error", "-i", os.path.abspath(media.path), "-filter_complex", graph,
                             "-map", "[out]", "-ac", str(media.audio_channels), "-ar", str(media.audio_sample_rate),
                             "-f", RAW_AUDIO_FORMAT, "-"], capture_output=True, cwd=folder)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()[-ERROR_PREVIEW_CHARACTERS:]
        raise DenoiserError(f"denoisers: ffmpeg falló con «{name or prefilter}»: {detail}")
    processed = np.frombuffer(result.stdout, np.float32).reshape(-1, media.audio_channels)
    if reference is None:
        return processed
    delay = estimate_delay(reference.mean(axis=1), processed.mean(axis=1), media.audio_sample_rate)
    return align(processed, delay, len(reference))
