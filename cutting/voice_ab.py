"""Arma un A/B/C… para escuchar limpiezas de la voz: el mismo tramo del crudo con cada variante, todas a -14 LUFS.

Cada variante pasa por el mismo camino que el corte (cleanup.py) sobre el crudo entero y después se toma el tramo, así
lo que se escucha es lo que va a hacer cutting/cut.py. Mide, con las máscaras del crudo original: ruido en las pausas,
voz, cuánto se despega la voz, el «salto» del fondo al lado de la voz, cuánto quedan las respiraciones sobre el fondo y
si cambia el timbre de la voz (por octava, contra la versión tal cual).
"""
import json
import math
import os
import string
import sys
import tempfile

import cutting_paths  # noqa: F401
from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402
from cli_support import decimal, display_path, fail, make_reporter  # noqa: E402
from checks import measure_loudness  # noqa: E402
from cleanup import Cleanup, clean_audio, plan_for  # noqa: E402
from cut_render import RenderError, run_ffmpeg  # noqa: E402
from cut_settings import (AB_DEFAULT_SECONDS, AB_TRIAL_BACKGROUND_DB, EXIT_FAILED, EXIT_OK,  # noqa: E402
                          EXIT_USAGE, TOOL_VERSION, VOICE_HIGHPASS_FILTER)
from cut_words import TranscriptionError, load_precise_words  # noqa: E402
from denoisers import DenoiserError  # noqa: E402
from loudness_normalization import LoudnessError, normalization_for_input  # noqa: E402
from media_probe import MediaError, probe  # noqa: E402
from quiet_pauses import plan_pauses  # noqa: E402
from reel_contracts import TARGET_LOUDNESS_LUFS, WORDS_SUFFIX  # noqa: E402
from thresholds import ENERGY_WINDOW_SECONDS  # noqa: E402
from voice_analysis import analyze, load_mono  # noqa: E402
from voice_measure import TIMBRE_BANDS_HZ, masks_from_plan, measure, noise_change, timbre_change  # noqa: E402

use_utf8_output()

PROGRAM = "voice_ab.py"
REFERENCE = "tal_cual"
VARIANTS = {
    "tal_cual": Cleanup(lower_breaths=False),
    "respiraciones": Cleanup(),
    "pausas": Cleanup(background_db=AB_TRIAL_BACKGROUND_DB),
    "pausas_afftdn": Cleanup(background_db=AB_TRIAL_BACKGROUND_DB, denoiser="afftdn_muestra"),
    "pausas_anlmdn": Cleanup(background_db=AB_TRIAL_BACKGROUND_DB, denoiser="anlmdn"),
    "pausas_afwtdn": Cleanup(background_db=AB_TRIAL_BACKGROUND_DB, denoiser="afwtdn"),
    "arnndn": Cleanup(denoiser="arnndn"),
    "pausas_arnndn": Cleanup(background_db=AB_TRIAL_BACKGROUND_DB, denoiser="arnndn"),
    "pausas_arnndn_70": Cleanup(background_db=AB_TRIAL_BACKGROUND_DB, denoiser="arnndn_70"),
    "pausas_arnndn_50": Cleanup(background_db=AB_TRIAL_BACKGROUND_DB, denoiser="arnndn_50"),
    "graves_100": Cleanup(lower_breaths=False, prefilter=VOICE_HIGHPASS_FILTER),   # descartado: referencia del timbre
}
DEFAULT_VARIANTS = ("tal_cual", "respiraciones")
EPILOG = f"""ejemplos:
  python cutting/{PROGRAM} "2 Crudos/clip.MP4" --transcripcion "3 Editados/clip/cortes/clip.words.json" --salida "<temporal>"
  python cutting/{PROGRAM} "2 Crudos/clip.MP4" --transcripcion … --salida … --desde 12,5 --hasta 30 \\
      --variantes tal_cual,pausas,pausas_afftdn,pausas_arnndn_70

variantes (en el orden en que se pasan: la primera es A, la segunda B…):
""" + "\n".join(f"  {name:18s} {cleanup.describe()}" for name, cleanup in VARIANTS.items()) + f"""

qué escribe:
  <crudo>_A_<variante>.wav, <crudo>_B_<variante>.wav… a {TARGET_LOUDNESS_LUFS:g} LUFS. Escuchalos con auriculares.

códigos de salida:
  0    A/B escrito
  1    ffmpeg no pudo leer el crudo, falta el modelo de arnndn o no se pudo escribir el audio
  2    uso incorrecto
"""


def parse_seconds(text):
    try:
        return float(text.replace(",", "."))
    except ValueError as error:
        raise UsageError(f"«{text}» no es un tiempo en segundos") from error


def parse_variants(text):
    names = [name.strip() for name in text.split(",") if name.strip()]
    unknown = [name for name in names if name not in VARIANTS]
    if unknown or not names:
        raise UsageError(f"no conozco la variante {', '.join(unknown) or '(ninguna)'}: hay {', '.join(VARIANTS)}")
    return names


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], epilog=EPILOG)
    parser.add_argument("crudo", metavar="CRUDO", help="el video o audio (nunca se modifica)")
    parser.add_argument("--transcripcion", metavar="WORDS", required=True,
                        help="su transcripción precisa (dónde están las palabras, para no tocarlas)")
    parser.add_argument("--salida", metavar="CARPETA", required=True, help="dónde dejar los audios")
    parser.add_argument("--desde", type=parse_seconds, default=0.0, metavar="SEGUNDOS", help="inicio del tramo (por defecto 0)")
    parser.add_argument("--hasta", type=parse_seconds, metavar="SEGUNDOS",
                        help=f"fin del tramo (por defecto {decimal(AB_DEFAULT_SECONDS, 0)} s después del inicio)")
    parser.add_argument("--variantes", type=parse_variants, default=list(DEFAULT_VARIANTS), metavar="LISTA",
                        help=f"variantes separadas por comas (por defecto {','.join(DEFAULT_VARIANTS)})")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON en stdout")
    add_standard_options(parser, PROGRAM, TOOL_VERSION)
    return parser


def _write_excerpt(audio, media, start, end, path):
    """El tramo del audio limpio, al volumen de los reels (TARGET_LOUDNESS_LUFS), en un .wav. Se normaliza como el
    motor, en dos pasadas (verification/loudness_normalization.py): así las variantes se comparan con una ganancia fija
    cada una, sin el bombeo de la pasada única."""
    first, last = int(start * media.audio_sample_rate), int(end * media.audio_sample_rate)
    name = os.path.basename(path)
    with tempfile.TemporaryDirectory(prefix="slate_ab_") as work:
        raw = os.path.join(work, "tramo.raw")
        audio[first:last].tofile(raw)
        source = ["-f", "f32le", "-ar", str(media.audio_sample_rate), "-ac", str(media.audio_channels), "-i", raw]
        try:
            loudness = normalization_for_input(source, f"el tramo de «{name}»")
        except LoudnessError as error:
            raise RenderError(f"voice_ab: no pude medir el volumen de «{name}»: {error}") from error
        run_ffmpeg([*source, "-af", loudness.audio_filter, "-ar", str(media.audio_sample_rate), path], f"armar {name}")


def build_ab(media, words, names, start, end, folder, on_variant=None):
    """Escribe una versión por variante y mide cada una. Devuelve una lista de dict (una por variante).

    El timbre se compara contra la versión tal cual (si no se pidió, se arma igual y no se deja)."""
    analysis = analyze(load_mono(media.path))
    stem = os.path.splitext(os.path.basename(media.path))[0]
    first_window, windows = int(start / ENERGY_WINDOW_SECONDS), int((end - start) / ENERGY_WINDOW_SECONDS)
    masks = masks_from_plan(plan_pauses(analysis, words), analysis, first_window, windows)
    # La referencia (tal cual) se arma primero, se haya pedido o no y en el lugar que sea: el timbre de cada variante
    # se mide contra ella. Las letras siguen el orden pedido.
    built = {}
    for name in [REFERENCE] + [name for name in names if name != REFERENCE]:
        if on_variant:
            on_variant(name)
        plan = plan_for(analysis, words, VARIANTS[name])
        audio = clean_audio(media, plan, VARIANTS[name])
        listened = name in names
        letter = string.ascii_uppercase[names.index(name)] if listened else "ref"
        path = os.path.join(folder, f"{stem}_{letter}_{name}.wav") if listened else os.path.join(folder, f"{stem}_ref.wav")
        _write_excerpt(audio, media, start, end, path)
        built[name] = (letter, path, plan, measure(load_mono(path), masks))
        if not listened:
            os.remove(path)
    reference = built[REFERENCE][3]
    rows = []
    for name in names:
        letter, path, plan, measured = built[name]
        deltas, largest = timbre_change(reference, measured)
        rows.append({"letra": letter, "variante": name, "que_hace": VARIANTS[name].describe(), "archivo": path,
                     "ruido_pausas_db": measured_value(measured.pause_db), "voz_db": measured_value(measured.voice_db),
                     "voz_sobre_ruido_db": measured_value(measured.separation_db),
                     "salto_del_fondo_db": measured_value(measured.background_jump_db),
                     "respiraciones_sobre_el_fondo_db": measured_value(measured.breath_over_pause_db),
                     "timbre_por_octava_db": [measured_value(delta) for delta in deltas],
                     "timbre_cambio_maximo_db": measured_value(largest),
                     "ruido_por_octava_db": [measured_value(delta) for delta in noise_change(reference, measured)],
                     "lufs": measured_value(measure_loudness(path)), "respiraciones_bajadas": len(plan.breaths)})
    return rows


def measured_value(value, digits=1):
    """Una medición redondeada, o None si no se pudo medir (un tramo sin respiraciones da NaN): así el --json es JSON
    válido para cualquier lector, también los estrictos como JSON.parse."""
    if value is None or not math.isfinite(value):
        return None
    return round(value, digits)


UNMEASURED_CELL = "—"


def _cell(value):
    """Una medición para la tabla: con coma decimal, o una raya si no se pudo medir."""
    return UNMEASURED_CELL if value is None else decimal(value, 1)


def print_table(rows, stream):
    stream.write(f"{'':3s}{'variante':18s} {'pausas':>8s} {'voz':>8s} {'voz−ruido':>10s} {'salto':>7s} "
                 f"{'resp.':>7s} {'timbre máx':>11s}\n")
    for row in rows:
        stream.write(f"{row['letra']:3s}{row['variante']:18s} {_cell(row['ruido_pausas_db']):>8s} "
                     f"{_cell(row['voz_db']):>8s} {_cell(row['voz_sobre_ruido_db']):>10s} "
                     f"{_cell(row['salto_del_fondo_db']):>7s} {_cell(row['respiraciones_sobre_el_fondo_db']):>7s} "
                     f"{_cell(row['timbre_cambio_maximo_db']):>11s}\n")
    octaves = ", ".join(f"{low}-{high}" for low, high in TIMBRE_BANDS_HZ)
    for key, title in (("timbre_por_octava_db", "timbre de la voz"), ("ruido_por_octava_db", "ruido de las pausas")):
        stream.write(f"{title} por octava ({octaves} Hz), contra tal cual (dB):\n")
        for row in rows:
            stream.write(f"  {row['letra']} {row['variante']:18s}"
                         + " ".join(f"{_cell(delta):>6s}" for delta in row[key]) + "\n")
    for row in rows:
        stream.write(f"{row['letra']} · {row['que_hace']}: {display_path(row['archivo'])}\n")


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    reporter, json_mode, _ = make_reporter(arguments)
    document = {"ok": True, "version": TOOL_VERSION}
    try:
        options = build_parser().parse_args(arguments)
        if not os.path.isfile(options.crudo):
            raise UsageError(f"no encuentro «{options.crudo}»")
        if not options.transcripcion.endswith(WORDS_SUFFIX) or not os.path.isfile(options.transcripcion):
            raise UsageError(f"no encuentro la transcripción «{options.transcripcion}» (un {WORDS_SUFFIX})")
        end = options.hasta if options.hasta is not None else options.desde + AB_DEFAULT_SECONDS
        if end <= options.desde:
            raise UsageError("--hasta tiene que ser mayor que --desde")
        if os.path.normcase(os.path.abspath(options.salida)) == os.path.normcase(os.path.dirname(os.path.abspath(options.crudo))):
            raise UsageError("la salida es la carpeta del crudo, y los crudos no se tocan: elegí otra carpeta")
        words = load_precise_words(options.transcripcion)
        media = probe(options.crudo, require_video=False)
        os.makedirs(options.salida, exist_ok=True)
        reporter.total_steps = len(options.variantes) + (REFERENCE not in options.variantes)
        rows = build_ab(media, words, options.variantes, options.desde, min(end, media.duration), options.salida,
                        on_variant=lambda name: reporter.step(f"Variante {name}: {VARIANTS[name].describe()}"))
        reporter.stop()
    except (UsageError, TranscriptionError) as error:
        return fail(reporter, json_mode, document, "uso", f"{error}. Corré {PROGRAM} --help", EXIT_USAGE, PROGRAM)
    except (MediaError, RenderError, DenoiserError) as error:
        return fail(reporter, json_mode, document, "audio", str(error), EXIT_FAILED, PROGRAM)
    if json_mode:
        print(json.dumps(dict(document, variantes=rows), ensure_ascii=False))
        return EXIT_OK
    print_table(rows, sys.stdout)
    reporter.line(f"✔ {len(rows)} versiones a {TARGET_LOUDNESS_LUFS:g} LUFS: escuchalas con auriculares", "ok")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
