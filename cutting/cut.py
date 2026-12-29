"""Corta el crudo en los tramos que pedís, con cada corte en silencio y sin comerse ninguna palabra.

Los tramos se piden por texto (primera y última palabra, buscadas en la transcripción precisa del crudo) y, como
respaldo, por tiempos. Cada corte se ubica donde la voz se apaga, con fundidos de 12 ms, y antes de cortar se pasa por
el mismo chequeo del verificador. Escribe el video cortado, su lista de cortes, su transcripción (con los tiempos del
corte, sin volver a transcribir) y su texto.
"""
import argparse
import json
import os
import shlex
import sys
from dataclasses import dataclass, field

import cutting_paths  # noqa: F401
from cli_common import SpanishParser, UsageError, add_standard_options, prompting_allowed, use_utf8_output  # noqa: E402
from cli_support import (Interrupted, decimal as _decimal, display_path, fail, ignore_second_interrupt,  # noqa: E402
                         install_signal_handlers, make_reporter)
from settings import DOUBTFUL_CONFIDENCE  # noqa: E402
from terminal_report import SYMBOLS as SUMMARY_SYMBOLS  # noqa: E402
from voice_analysis import analyze, load_mono  # noqa: E402
from transcriber import voice_masks_from_analysis  # noqa: E402
from cleanup import Cleanup, clean_audio, plan_for  # noqa: E402
from cut_settings import (AGENT_OVERRIDE_VARIABLE, AIR_CUSTOM, AIR_LOOSE, AIR_TIGHT, DEFAULT_BACKGROUND_DB,  # noqa: E402
                          DEFAULT_DENOISER, DURATION_TOLERANCE_SECONDS, ENDING_TAIL_AFTER_WORD_SECONDS,
                          LOOSE_LEAD_BEFORE_VOICE_SECONDS, MIN_ENDING_TAIL_AFTER_WORD_SECONDS,
                          LOOSE_TAIL_AFTER_WORD_SECONDS, MAX_AIR_SECONDS, MAX_EDGE_SHIFT_SECONDS,
                          MIN_LEAD_BEFORE_VOICE_SECONDS, MIN_OUT_TAIL_SECONDS, NO_DENOISER,
                          TIGHT_LEAD_BEFORE_VOICE_SECONDS, TIGHT_TAIL_AFTER_WORD_SECONDS,
                          EXIT_CANCELLED, EXIT_FAILED, EXIT_OK, EXIT_USAGE, TOOL_NAME, TOOL_VERSION)
from denoisers import ARNNDN_PREFIX, DENOISERS, INSTALL_COMMAND, DenoiserError, check_arnndn_model  # noqa: E402
from quiet_pauses import breaths_inside, sustained_voice  # noqa: E402
from cut_manifest import (build_manifest, default_base, discard, output_paths, publish, same_file,  # noqa: E402
                          staging_paths, write_json_atomically, write_text_atomically)
from cut_points import (CutAir, PlacementError, VerifierProbe, check_with_verifier, ignore_clicks,  # noqa: E402
                        join_adjacent, place_segments, placement_masks)
from voice_pacing import NATURAL, natural_pacing
from thresholds import MIN_END_TAIL_SECONDS  # noqa: E402
from cut_render import RenderError, render_cut  # noqa: E402
from cut_words import TranscriptionError, load_precise_words, plain_text, remap_words, to_json_items  # noqa: E402
from fillers import fillers_inside, find_fillers  # noqa: E402
from media_probe import MediaError, probe, stream_durations  # noqa: E402
from reel_contracts import PAUSE_MARKS_SUFFIX, WORDS_SUFFIX, relative_path  # noqa: E402
from inner_pauses import (DECIDER_LABELS, KIND_LABELS, MarksError, PauseOptions, find_pauses, load_marks,  # noqa: E402
                          normalized, orphan_marks, pauses_document, resolve_marks, shorten_pauses)
from pause_signals import MotionError, measure_motion  # noqa: E402
from cut_settings import (EMPHASIS_MAX_SECONDS, MICRO_PAUSE_MAX_SECONDS, SENTENCE_MAX_SECONDS,  # noqa: E402
                          UNINTENTIONAL_TARGET_SECONDS)
from segment_requests import RequestError, TextRequest, TimeRequest, resolve_all  # noqa: E402

use_utf8_output()

PROGRAM = "cut.py"
PREVIEW_WORDS = 5
ERROR_CODES = {"usage": "uso", "request": "tramo", "placement": "corte", "media": "crudo", "render": "render",
               "cancelled": "cancelado"}
EPILOG = f"""ejemplos:
  python cutting/{PROGRAM} "2 Raw/clip.MP4" --salida "3 Edited/clip/cuts" \\
      --tramo "¿Te imaginas" "artificial?" --tramo "Hola, soy" "tu trabajo." --plan
  python cutting/{PROGRAM} "2 Raw/clip.MP4" --salida "3 Edited/clip/cuts" --tramo "Vamos a ver [2]" "trabajar."
  python cutting/{PROGRAM} "2 Raw/clip.MP4" --salida "3 Edited/clip/cuts" --tiempos 25,7 29,9

tramos:
  --tramo DESDE HASTA   desde esas palabras hasta esas otras (las dos incluidas). Mayúsculas, tildes y signos no
                        importan. Si DESDE aparece más de una vez, el error lista cada una con su tiempo: elegí con
                        «texto [2]». HASTA se busca desde DESDE en adelante («[2]» cuenta desde ahí).
  --tiempos INICIO FIN  en segundos del crudo, tal cual (para lo que la transcripción no tiene). También se revisan.
  Los tramos van en el orden en que los pasás: uno repetido o fuera de orden (un cold open) también vale.

dónde va cada corte (al ras, para que el reel vaya rápido):
  El inicio, {_decimal(TIGHT_LEAD_BEFORE_VOICE_SECONDS)} s antes de que se escuche la primera palabra y nunca antes de que termine lo anterior. El
  fin, {_decimal(TIGHT_TAIL_AFTER_WORD_SECONDS)} s después de la última palabra o, si en el crudo sigue algo antes (otra palabra, una muletilla,
  una respiración), en el silencio que queda. Los dos en un cuadro del video y con fundidos de 12 ms. Si el
  verificador todavía oye la voz en un borde (una «s» larga), ese borde se corre hacia el silencio, hasta
  {_decimal(MAX_EDGE_SHIFT_SECONDS)} s. Si igual un corte se comería una palabra, no se corta nada y se dice cuál.
  El último tramo deja además {_decimal(ENDING_TAIL_AFTER_WORD_SECONDS)} s después de la última palabra, el aire del final del video:
  los {_decimal(MIN_END_TAIL_SECONDS)} s que pide el verificador más margen para que sobrevivan al redondeo a cuadros de la
  unión y del render. Si en el crudo sigue algo antes, al menos {_decimal(MIN_ENDING_TAIL_AFTER_WORD_SECONDS)} s.
  --continues      el clip sigue con otro en el reel (cutting/join_clips.py): su último tramo también va al ras.
                   Usalo en todos los clips menos el último.
  --loose          más aire para un podcast o un video pausado: {_decimal(LOOSE_LEAD_BEFORE_VOICE_SECONDS)} s antes de la voz y
                   {_decimal(LOOSE_TAIL_AFTER_WORD_SECONDS)} s después de la última palabra.
  --lead S, --tail S  el aire a medida, en segundos (también sobre --loose). Queda anotado en la lista de cortes.

las pausas entre palabras (adentro de cada tramo):
  Cada silencio entre dos palabras se mide de la voz de una a la de la otra (sin respiraciones ni ruidos) y se
  clasifica sin IA: micropausa (hasta {_decimal(MICRO_PAUSE_MAX_SECONDS)} s, no se toca), duda en el medio de una frase (se achica a
  {_decimal(UNINTENTIONAL_TARGET_SECONDS)} s), entre oraciones o después de una coma (hasta {_decimal(SENTENCE_MAX_SECONDS)} s), énfasis antes de una palabra que
  se remarca (hasta {_decimal(EMPHASIS_MAX_SECONDS)} s), acción (la persona hace algo, como cebar el mate: el crudo se mueve mucho más
  que mientras habla; se respeta) o con voz adentro (una muletilla: no se toca). El movimiento se mide siempre en el
  crudo. Cada pausa tiene un id y una confianza; quedan en <corte>.pauses.json, y Claude las revisa con
  cutting/review_pauses.py. Las marcas de <crudo>.pause_marks.json (de la persona, en Reloop, o de Claude) ganan.
  --keep-pause ANTES DESPUÉS  respeta tal cual la pausa entre esas dos palabras (repetible)
  --keep-pauses               no achica ninguna pausa
  --emphasis PALABRA          una pausa justo antes de esa palabra es de énfasis (repetible)

el sonido de las pausas:
  Las respiraciones (agudos sin voz, separados de la voz por un silencio) se bajan hasta el nivel del ruido de la
  habitación, con fundidos (--dejar-respiraciones lo apaga). Nunca se toca una palabra, la voz ni una «s» pegada a
  ella. Además, lo que Guido eligió en el A/B (la D, 26/11/2026): el fondo de las pausas baja 8 dB (--bajar-fondo 0
  lo apaga) y la voz pasa por arnndn al 50 % (--quitar-ruido ninguno lo apaga). arnndn necesita su modelo, que se
  instala una vez por compu con python cutting/install_models.py; si no está, el corte sale igual sin ese reductor,
  con un aviso, y la lista de cortes lo anota.

qué escribe (en --salida, que es la carpeta «cortes» del proyecto; si no, en la carpeta de la transcripción):
  <crudo>_cut.mp4         el video cortado (HDR de iPhone pasado a SDR, solo la pista de audio AAC)
  <crudo>_cut.cuts.json   la lista de cortes que lee el verificador
  <crudo>_cut.words.json  la transcripción del corte, con los tiempos del corte (para reel.py y reloop.py upload)
  <crudo>_cut.txt         el texto
  <crudo>_cut.pauses.json las pausas entre palabras, con su clase, sus señales y en cuánto quedaron
  Con --plan no escribe nada: muestra los tramos, las pausas, las muletillas y las palabras dudosas (el borrador).

códigos de salida:
  0    corte hecho (o plan mostrado)
  1    algún corte se comería una palabra, o ffmpeg no pudo leer o escribir el video
  2    uso incorrecto: falta el crudo, la transcripción o los tramos, un texto no aparece o aparece varias veces,
       la salida ya existe (usá --nombre o --force) o es la carpeta del crudo
  130  cancelado con Ctrl+C (no queda nada a medias)
  143  cortado por el sistema (SIGTERM)

uso desde agentes y scripts:
  --json imprime un solo documento JSON en stdout, también si falla ({{"ok": false, "error": {{"code": …}}}}).
  Bajo un agente (CLAUDECODE=1, AI_AGENT, CODEX_SESSION_ID…) nunca pregunta y la salida es plana;
  {AGENT_OVERRIDE_VARIABLE}=1 lo fuerza y {AGENT_OVERRIDE_VARIABLE}=0 lo apaga.
"""


def parse_seconds(text):
    """Segundos con punto o coma decimal («25,7» o «25.7»)."""
    try:
        return float(text.replace(",", "."))
    except ValueError as error:
        raise UsageError(f"«{text}» no es un tiempo en segundos (por ejemplo 25,7)") from error


def _air_parser(flag, minimum):
    """Seconds of air for --lead or --tail, between minimum and MAX_AIR_SECONDS."""
    def parse(text):
        value = parse_seconds(text)
        if not minimum - 1e-9 <= value <= MAX_AIR_SECONDS:
            raise UsageError(f"{flag} «{text}»: los segundos de aire van de {_decimal(minimum)} a "
                             f"{_decimal(MAX_AIR_SECONDS)} (por ejemplo 0,1)")
        return value
    return parse


def choose_air(options):
    """Use the selected pacing preset and apply any explicit timing overrides."""
    lead = LOOSE_LEAD_BEFORE_VOICE_SECONDS if options.loose else TIGHT_LEAD_BEFORE_VOICE_SECONDS
    tail = LOOSE_TAIL_AFTER_WORD_SECONDS if options.loose else TIGHT_TAIL_AFTER_WORD_SECONDS
    mode = AIR_LOOSE if options.loose else AIR_TIGHT
    if options.lead is not None or options.tail is not None:
        mode = AIR_CUSTOM
    return CutAir(lead=lead if options.lead is None else options.lead,
                  tail=tail if options.tail is None else options.tail, ending_air=not options.continues, mode=mode)


def describe_air(air):
    """The air in one line, for the plan."""
    names = {AIR_TIGHT: "al ras", AIR_LOOSE: "suelto (--loose)", AIR_CUSTOM: "a medida (--lead/--tail)"}
    ending = (f"; el último tramo, {_decimal(ENDING_TAIL_AFTER_WORD_SECONDS)} s (el final del video; al menos "
              f"{_decimal(MIN_ENDING_TAIL_AFTER_WORD_SECONDS)} s si en el crudo sigue algo antes)" if air.ending_air
              else "; el clip sigue con otro (--continues): el último tramo lleva el mismo aire")
    return (f"Aire de los cortes: {names[air.mode]}, {_decimal(air.lead)} s antes de la voz y {_decimal(air.tail)} s "
            f"después de la última palabra{ending}")


def parse_decibels(text):
    """dB a bajar, 0 o más («8» o «8,5»)."""
    value = parse_seconds(text)
    if value < 0:
        raise UsageError(f"--bajar-fondo «{text}»: cuántos dB bajar, 0 o más")
    return value


class AppendText(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        namespace.requests = (namespace.requests or []) + [TextRequest(values[0], values[1])]


class AppendTimes(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        namespace.requests = (namespace.requests or []) + [TimeRequest(parse_seconds(values[0]), parse_seconds(values[1]))]


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], epilog=EPILOG)
    parser.add_argument("crudo", nargs="?", metavar="CRUDO", help="el video sin editar (nunca se modifica)")
    parser.add_argument("--tramo", nargs=2, action=AppendText, dest="requests", metavar=("DESDE", "HASTA"),
                        help="tramo por texto: desde esas palabras hasta esas otras (repetible, en orden)")
    parser.add_argument("--tiempos", nargs=2, action=AppendTimes, dest="requests", metavar=("INICIO", "FIN"),
                        help="tramo por tiempos, en segundos del crudo (repetible, en orden)")
    parser.add_argument("--transcripcion", metavar="WORDS",
                        help="la transcripción precisa del crudo (por defecto, <salida>/<crudo>.words.json)")
    parser.add_argument("--salida", metavar="CARPETA",
                        help="dónde escribir el corte (por defecto, la carpeta de --transcripcion)")
    parser.add_argument("--nombre", metavar="BASE", help="nombre de las salidas sin extensión (por defecto, <crudo>_cut)")
    parser.add_argument("--dejar-respiraciones", action="store_true",
                        help="no baja las respiraciones de las pausas (por defecto se bajan al nivel del fondo)")
    parser.add_argument("--bajar-fondo", type=parse_decibels, default=DEFAULT_BACKGROUND_DB, metavar="DB",
                        help=f"cuántos dB baja el fondo de las pausas (por defecto {DEFAULT_BACKGROUND_DB:g}; 0 lo apaga)")
    parser.add_argument("--quitar-ruido", choices=sorted(DENOISERS) + [NO_DENOISER], default=DEFAULT_DENOISER,
                        metavar="NOMBRE", help="reductor de ruido de FFmpeg: " + ", ".join(sorted(DENOISERS)) +
                        f" (por defecto {DEFAULT_DENOISER}; {NO_DENOISER} lo apaga)")
    parser.add_argument("--loose", action="store_true",
                        help=f"más aire ({_decimal(LOOSE_LEAD_BEFORE_VOICE_SECONDS)} s antes de la voz y "
                        f"{_decimal(LOOSE_TAIL_AFTER_WORD_SECONDS)} s después), para un podcast o un video pausado")
    parser.add_argument("--lead", type=_air_parser("--lead", MIN_LEAD_BEFORE_VOICE_SECONDS), metavar="SEGUNDOS",
                        help=f"aire antes de la voz de cada tramo (por defecto {_decimal(TIGHT_LEAD_BEFORE_VOICE_SECONDS)}, "
                        "al ras)")
    parser.add_argument("--tail", type=_air_parser("--tail", MIN_OUT_TAIL_SECONDS), metavar="SEGUNDOS",
                        help=f"aire después de la última palabra de cada tramo (por defecto "
                        f"{_decimal(TIGHT_TAIL_AFTER_WORD_SECONDS)}, al ras)")
    parser.add_argument("--keep-pause", nargs=2, action="append", dest="keep_pause", default=[],
                        metavar=("ANTES", "DESPUES"),
                        help="respeta tal cual la pausa entre esas dos palabras (repetible; por ejemplo cuando ceba el mate)")
    parser.add_argument("--keep-pauses", action="store_true", help="no achica ninguna pausa entre palabras")
    parser.add_argument("--emphasis", action="append", default=[], metavar="PALABRA",
                        help="palabra clave: una pausa justo antes de ella es de énfasis (repetible)")
    parser.add_argument("--continues", action="store_true",
                        help="el clip sigue con otro en el reel (join_clips.py): el último tramo no deja el aire del "
                        "final del video")
    parser.add_argument("-n", "--plan", action="store_true", help="muestra dónde va cada corte sin escribir nada")
    parser.add_argument("-f", "--force", action="store_true", help="pisa las salidas si ya existen")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON en stdout (para scripts y agentes)")
    parser.add_argument("--no-input", action="store_true", help="nunca preguntar: si falta algo, sale con 2")
    add_standard_options(parser, PROGRAM, TOOL_VERSION)
    parser.set_defaults(requests=None)
    return parser


def _ask(question, input_stream, prompt_stream):
    prompt_stream.write(question)
    prompt_stream.flush()
    answer = input_stream.readline()
    if not answer:
        raise UsageError("se cerró la entrada antes de terminar")
    return answer.strip().strip("\"'")


def ask_for_missing(options, reporter, input_stream=None, prompt_stream=None):
    """Con una persona en la terminal: pregunta el crudo y los tramos que falten (Ctrl+C cancela)."""
    input_stream, prompt_stream = input_stream or sys.stdin, prompt_stream or sys.stderr
    while not options.crudo:
        path = _ask("¿Qué crudo corto? (arrastralo acá o escribí la ruta): ", input_stream, prompt_stream)
        if os.path.isfile(path):
            options.crudo = path
            reporter.line(f"✓ crudo › {path}", "ok")
        else:
            reporter.line(f"✘ no encuentro «{path}»: probá de nuevo (o Ctrl+C para salir)", "error")
    if not options.salida and not options.transcripcion:
        options.salida = _ask("¿En qué carpeta lo dejo? (la de cortes del proyecto, «3 Edited/<proyecto>/cuts»): ", input_stream, prompt_stream)
        reporter.line(f"✓ salida › {options.salida}", "ok")
    if options.requests:
        return
    requests = []
    while True:   # hasta que se deja vacío (con al menos un tramo)
        number = len(requests) + 1
        start = _ask(f"Tramo {number}, desde qué palabras (Enter para terminar): ", input_stream, prompt_stream)
        if not start:
            if requests:
                break
            reporter.line("✘ hace falta al menos un tramo", "error")
            continue
        end = _ask(f"Tramo {number}, hasta qué palabras: ", input_stream, prompt_stream)
        requests.append(TextRequest(start, end))
        reporter.line(f"✓ tramo {number} › «{start}» → «{end}»", "ok")
    options.requests = requests


def missing_inputs(options):
    missing = []
    if not options.crudo:
        missing.append("CRUDO")
    if not options.salida and not options.transcripcion:
        missing.append("--salida o --transcripcion")
    if not options.requests:
        missing.append("--tramo DESDE HASTA (o --tiempos INICIO FIN)")
    return missing


@dataclass
class Paths:
    raw: str
    raw_words: str
    folder: str
    outputs: dict


def resolve_paths(options):
    """Crudo, transcripción, carpeta y salidas. UsageError si algo falta, no existe o pisaría algo."""
    if not os.path.isfile(options.crudo):
        raise UsageError(f"no encuentro el crudo «{options.crudo}» (pasá la ruta entera y entre comillas)")
    stem = os.path.splitext(os.path.basename(options.crudo))[0]
    folder = options.salida or os.path.dirname(os.path.abspath(options.transcripcion))
    raw_words = options.transcripcion or os.path.join(folder, stem + WORDS_SUFFIX)
    if not os.path.isfile(raw_words):
        raise UsageError(f"no encuentro la transcripción del crudo «{raw_words}»: transcribilo primero con "
                         f"python transcription/transcribe.py \"{options.crudo}\" --salida \"{folder}\"")
    if os.path.exists(folder) and not os.path.isdir(folder):
        raise UsageError(f"--salida «{folder}» existe y no es una carpeta")
    if os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.dirname(os.path.abspath(options.crudo))):
        raise UsageError("la salida es la carpeta del crudo, y los crudos no se tocan: pasá --salida "
                         "\"3 Edited/<proyecto>/cuts\"")
    outputs = output_paths(folder, options.nombre or default_base(options.crudo))
    inputs = {"el crudo": options.crudo, "la transcripción del crudo": raw_words}
    for label, source in inputs.items():
        clash = next((path for path in outputs.values() if same_file(path, source)), None)
        if clash:
            raise UsageError(f"la salida «{os.path.basename(clash)}» sería {label}: con ese --nombre el corte pisaría su "
                             "entrada (ni con --force). Elegí otro, por ejemplo <crudo>_cut")
    existing = [path for path in outputs.values() if os.path.exists(path)]
    if existing and not options.force and not options.plan:
        raise UsageError("ya existe " + ", ".join(f"«{os.path.basename(path)}»" for path in existing) +
                         ": elegí otro nombre con --nombre (por ejemplo <crudo>_cut_v2) o pisalo con --force")
    return Paths(options.crudo, raw_words, folder, outputs)


@dataclass
class Plan:
    media: object = None
    words: list = field(default_factory=list)
    placed: list = field(default_factory=list)
    cut_words: list = field(default_factory=list)
    fillers: list = field(default_factory=list)
    cleanup: object = None
    warnings: list = field(default_factory=list)
    pause_plan: object = None
    breaths: list = field(default_factory=list)
    written: dict = field(default_factory=dict)
    duration: float = 0.0
    air: object = None
    pauses: list = field(default_factory=list)
    pause_warnings: list = field(default_factory=list)
    motion_source: str = None
    natural: bool = False


def choose_cleanup(options):
    """(la limpieza que se va a aplicar, avisos). Si el reductor pedido necesita el modelo de arnndn y no está (o no
    es el esperado), el corte sale igual sin ese reductor y se avisa cómo instalarlo: nunca falla en silencio."""
    denoiser = None if options.quitar_ruido == NO_DENOISER else options.quitar_ruido
    warnings = []
    if denoiser and denoiser.startswith(ARNNDN_PREFIX):
        try:
            check_arnndn_model()
        except DenoiserError as error:
            warnings.append(f"sin quitar ruido ({denoiser}): {error}. El resto (respiraciones y fondo) se aplica igual")
            denoiser = None
    return Cleanup(lower_breaths=not options.dejar_respiraciones, background_db=options.bajar_fondo,
                   denoiser=denoiser), warnings


def pause_options(options, paths, natural=False):
    """What the person asked for about pauses, plus the marks of <raw>.pause_marks.json (in the project folder).
    UsageError if the marks file is broken."""
    stem = os.path.splitext(os.path.basename(paths.raw))[0]
    try:
        marks = load_marks(os.path.join(paths.folder, stem + PAUSE_MARKS_SUFFIX))
    except MarksError as error:
        raise UsageError(str(error)) from error
    keep_pairs = tuple((normalized(before), normalized(after)) for before, after in options.keep_pause)
    emphasis = tuple(normalized(word) for word in options.emphasis)
    return PauseOptions(options.keep_pauses, keep_pairs, emphasis, resolve_marks(marks), natural), marks


def measure_pauses(plan, paths, options, analysis, samples, masks, placed, probe, review_pauses=None):
    """Classifies the pauses between words of the segments and splits the segments where they must be shortened.
    Motion is measured on the voice's raw file (paths.raw), never on an edited video (it may have text or another
    image on top)."""
    settings, marks = pause_options(options, paths, plan.natural)
    motion = None
    if any(segment.first_index is not None and segment.last_index > segment.first_index for segment in placed):
        try:
            motion = measure_motion(paths.raw)
            plan.motion_source = paths.raw
        except MotionError as error:
            plan.pause_warnings.append(f"no pude medir el movimiento del crudo ({error}): las pausas se clasifican sin "
                                       "esa señal")
    plan.pauses = find_pauses(plan.words, placed, masks, os.path.basename(paths.raw), analysis, samples, motion, settings)
    if review_pauses is not None:
        review_pauses(plan, analysis)
    for mark in orphan_marks(marks, plan.pauses):
        plan.pause_warnings.append(f"la marca de la pausa {mark['id']} ({mark.get('author')}) no encuentra su pausa en "
                                   "este corte (cambió el corte o la transcripción): la ignoro")
    found = {(normalized(pause.before_text), normalized(pause.after_text)) for pause in plan.pauses}
    for before, after in options.keep_pause:
        if (normalized(before), normalized(after)) not in found:
            plan.pause_warnings.append(f"--keep-pause «{before}» «{after}»: no hay una pausa entre esas dos palabras en "
                                       "los tramos")
    return shorten_pauses(placed, plan.words, masks, float(plan.media.frames_per_second), plan.media.duration,
                          plan.pauses, probe)


def build_plan(paths, options, reporter, *, review_pauses=None):
    reporter.step("Leyendo el crudo y su transcripción")
    plan = Plan()
    plan.media = probe(paths.raw)
    plan.words = load_precise_words(paths.raw_words)
    resolved = resolve_all(plan.words, options.requests)
    samples = load_mono(paths.raw)
    analysis = analyze(samples)
    masks = ignore_clicks(placement_masks(voice_masks_from_analysis(analysis)))
    reporter.step("Ubicando los cortes en silencio")
    plan.air = choose_air(options)
    plan.natural = (plan.air.mode == AIR_TIGHT and not options.keep_pauses
                    and natural_pacing(paths.outputs["video"]))
    verifier_probe = VerifierProbe(analysis, plan.words)
    placed = place_segments(plan.words, resolved, masks, float(plan.media.frames_per_second), plan.media.duration,
                            plan.air, verifier_probe, natural=plan.natural)
    plan.placed = measure_pauses(plan, paths, options, analysis, samples, masks, join_adjacent(placed), verifier_probe,
                                 review_pauses)
    check_with_verifier(analysis, plan.words, plan.placed)
    segments = [[segment.start, segment.end] for segment in plan.placed]
    plan.cut_words = remap_words(plan.words, segments)
    plan.fillers = fillers_inside(find_fillers(plan.words, sustained_voice(analysis)), plan.placed)
    plan.duration = sum(segment.duration for segment in plan.placed)
    plan.cleanup, plan.warnings = choose_cleanup(options)
    protected = [(pause.start, pause.end) for pause in plan.pauses if not pause.shortened] if plan.natural else ()
    plan.pause_plan = plan_for(analysis, plan.words, plan.cleanup, protected)
    if plan.natural:
        for pause in plan.pauses:
            if pause.confidence_reasons:
                plan.pause_warnings.append(f"{pause.start:.3f} s del crudo. " + " ".join(pause.confidence_reasons))
    plan.breaths = breaths_inside(plan.pause_plan, segments)
    return plan


def render_plan(plan, paths, options, reporter, plain_progress):
    reporter.step(f"Cortando el video ({len(plan.placed)} tramos)")
    segments = [[segment.start, segment.end] for segment in plan.placed]

    def progress(done, total):
        if plain_progress:
            reporter.line(f"    … tramo {done}/{total}")

    audio = clean_audio(plan.media, plan.pause_plan, plan.cleanup) if plan.cleanup.touches_audio else None
    # Todo se arma en temporales al lado de las salidas y se controla antes de publicar: con --force, un fallo no
    # deja nunca un video nuevo con la lista de cortes vieja (ni al revés)
    staged = staging_paths(paths.outputs)
    try:
        render_cut(plan.media, segments, staged["video"], audio=audio, on_segment=progress)
        reporter.step("Revisando el resultado y escribiendo la lista de cortes")
        check_rendered(staged["video"], plan.duration)
        write_json_atomically(staged["words"], to_json_items(plan.cut_words))
        write_text_atomically(staged["txt"], plain_text(plan.cut_words) + "\n")
        write_json_atomically(staged["pauses"], pauses_document(
            plan.pauses, relative_path(paths.raw, paths.folder), relative_path(paths.raw_words, paths.folder),
            relative_path(plan.motion_source, paths.folder) if plan.motion_source else None))
        options_record = {"hdr_a_sdr": plan.media.is_hdr, "cuadros_por_segundo": str(plan.media.frames_per_second),
                          "aire": plan.air.as_dict(),
                          "respiraciones_bajadas": len(plan.breaths), **plan.cleanup.as_dict(),
                          "pausas": {"achicadas": sum(pause.shortened for pause in plan.pauses),
                                     "no_achicar_ninguna": options.keep_pauses},
                          "avisos_del_sonido": plan.warnings}
        if plan.natural:
            options_record["pausas"]["mode"] = NATURAL
            options_record["pausas"]["edges_ms"] = [
                {"lead": round(segment.lead * 1000), "tail": round(segment.tail * 1000)}
                for segment in plan.placed if segment.lead is not None and segment.tail is not None]
        manifest = build_manifest(os.path.basename(paths.outputs["video"]), paths.raw, paths.raw_words, paths.folder,
                                  [[segment.start, segment.end] for segment in plan.placed],
                                  [segment.request for segment in plan.placed], options_record)
        write_json_atomically(staged["cuts"], manifest)
        publish(staged, paths.outputs)
    finally:
        discard(staged)
    plan.written = dict(paths.outputs)


def check_rendered(video_path, expected_seconds):
    """RenderError si el video escrito no dura lo que suman los tramos (en video o en audio)."""
    video_seconds, audio_seconds = stream_durations(video_path)
    if max(abs(video_seconds - expected_seconds), abs(audio_seconds - expected_seconds)) > DURATION_TOLERANCE_SECONDS:
        raise RenderError(f"el corte salió de {_decimal(video_seconds)} s de video y {_decimal(audio_seconds)} s de audio, "
                          f"y los tramos suman {_decimal(expected_seconds)} s")


def _segment_text(words, segment):
    if segment.first_index is None:
        return f"(por tiempos) {segment.request.describe()}"
    piece = words[segment.first_index:segment.last_index + 1]
    if len(piece) <= 2 * PREVIEW_WORDS:
        return "«" + plain_text(piece) + "»"
    return "«" + plain_text(piece[:PREVIEW_WORDS]) + " … " + plain_text(piece[-PREVIEW_WORDS:]) + "»"


def pauses(plan):
    """Silence between the last word of a segment and the first of the next one, already in the cut (also where a
    pause was shortened)."""
    result = []
    for number, (current, following) in enumerate(zip(plan.placed, plan.placed[1:]), start=1):
        if current.tail is not None and following.lead is not None:
            result.append((number, current.tail + following.lead))
    return result


def _signals_text(signals):
    parts = []
    if signals.get("punctuation"):
        parts.append(f"signo «{signals['punctuation']}»")
    if signals.get("motion_ratio") is not None:
        parts.append(f"movimiento {_decimal(signals['motion_ratio'], 1)}×")
    if signals.get("energy_jump_db") is not None:
        parts.append(f"energía {signals['energy_jump_db']:+.1f} dB".replace(".", ","))
    if signals.get("pitch_jump_semitones") is not None:
        parts.append(f"tono {signals['pitch_jump_semitones']:+.1f} st".replace(".", ","))
    if signals.get("emphasis_word"):
        parts.append("palabra clave")
    return ", ".join(parts) or "sin señales medidas"


def write_inner_pauses(plan, stream):
    """Each pause between words (short id, words, duration, kind, who decided, resulting length and why), then the
    pause warnings, which are written even when there is no pause to list (an orphan mark must always be reported)."""
    if plan.pauses:
        _write_pause_lines(plan, stream)
    for warning in plan.pause_warnings:
        stream.write(f"⚠ {warning}\n")


def _write_pause_lines(plan, stream):
    source = f" (movimiento medido en el crudo «{os.path.basename(plan.motion_source)}»)" if plan.motion_source else ""
    stream.write(f"Pausas entre palabras ({len(plan.pauses)}){source}:\n")
    for pause in plan.pauses:
        result = f"queda en {_decimal(pause.result_duration)} s" if pause.shortened else "queda igual"
        doubt = f" · confianza baja: {'; '.join(pause.confidence_reasons)}" if pause.confidence_reasons else ""
        stream.write(f"  [{pause.id[:7]}] tramo {pause.segment}: «{pause.before_text} | {pause.after_text}» "
                     f"{_decimal(pause.duration)} s · {KIND_LABELS[pause.kind]} ({DECIDER_LABELS[pause.decided_by]}) · "
                     f"{result} · {'; '.join(pause.reasons)} · {_signals_text(pause.signals)}{doubt}\n")


def doubtful_words(plan):
    return [word for word in plan.cut_words if word.confidence < DOUBTFUL_CONFIDENCE]


def print_plan(plan, paths, options, stream):
    """Los datos (stdout): los tramos, las pausas, las muletillas, las dudosas y lo que se escribió."""
    name = os.path.basename(paths.outputs["video"])
    stream.write(f"{os.path.basename(paths.raw)} → {name} · {len(plan.placed)} tramos · {_decimal(plan.duration, 1)} s "
                 f"(de {_decimal(plan.media.duration, 1)} s)\n")
    if plan.air:
        stream.write(describe_air(plan.air) + "\n")
    for number, segment in enumerate(plan.placed, start=1):
        air = ("" if segment.lead is None else
               f"  aire {_decimal(segment.lead)} s antes de la voz · {_decimal(segment.tail)} s después")
        stream.write(f"{number:3d}  {_decimal(segment.start)} → {_decimal(segment.end)} s ({_decimal(segment.duration)} s)"
                     f"{air}  {_segment_text(plan.words, segment)}\n")
    gaps = pauses(plan)
    if gaps:
        stream.write("Silencio en cada corte: " + "; ".join(f"{number}→{number + 1} {_decimal(gap)} s" for number, gap in gaps) + "\n")
    write_inner_pauses(plan, stream)
    if plan.fillers:
        stream.write(f"Voz sin transcribir adentro de los tramos ({len(plan.fillers)}), ¿una muletilla?:\n")
        for number, filler in plan.fillers:
            before, after = plan.words[filler.before_index], plan.words[filler.before_index + 1]
            stream.write(f"  tramo {number}: {_decimal(filler.start)}–{_decimal(filler.end)} s ({_decimal(filler.duration)} s) "
                         f"entre «{before.text}» y «{after.text}». Para sacarla: un tramo hasta «{before.text}» y otro "
                         f"desde «{after.text}»\n")
    if plan.breaths:
        stream.write(f"Respiraciones que se bajan al nivel del fondo ({len(plan.breaths)}):\n")
        for number, breath in plan.breaths:
            stream.write(f"  tramo {number}: {_decimal(breath.start)}–{_decimal(breath.end)} s del crudo "
                         f"({_decimal(breath.duration)} s, sus agudos {_decimal(breath.excess_db, 0)} dB sobre el fondo)\n")
    elif plan.cleanup and not plan.cleanup.lower_breaths:
        stream.write("Respiraciones: no se tocan (--dejar-respiraciones)\n")
    if plan.cleanup:
        stream.write(f"Sonido: {plan.cleanup.describe()}\n")
    for warning in plan.warnings:
        stream.write(f"⚠ {warning}\n")
    doubtful = doubtful_words(plan)
    if doubtful:
        stream.write(f"Dudosas en el corte ({len(doubtful)}, confianza menor a {_decimal(DOUBTFUL_CONFIDENCE)}): "
                     + ", ".join(f"{_decimal(word.start)} s «{word.text}»" for word in doubtful) + "\n")
    if plan.media.is_hdr:
        stream.write("El crudo es HDR (HLG/PQ): el corte sale en SDR bt709 para que no se vea lavado\n")
    if plan.written:
        stream.write("Escribió: " + ", ".join(display_path(plan.written[key]) for key in ("video", "cuts", "words", "txt", "pauses")) + "\n")
    elif options.plan:
        stream.write("Plan: no se escribió nada (sacá --plan para cortar)\n")
    stream.flush()


def json_document(plan, paths, options, error=None):
    document = {"ok": error is None, "version": TOOL_VERSION, "plan": bool(options and options.plan), "error": error}
    if paths:
        document.update({"crudo": paths.raw, "transcripcion": paths.raw_words, "salidas": plan.written if plan else {}})
    if plan and plan.placed:
        document.update({
            "duracion": round(plan.duration, 3),
            "cuadros_por_segundo": str(plan.media.frames_per_second),
            "hdr_a_sdr": plan.media.is_hdr,
            "aire": plan.air.as_dict() if plan.air else None,
            "tramos":[{"inicio": round(segment.start, 4), "fin": round(segment.end, 4), "duracion": round(segment.duration, 3),
                        "aire_antes": None if segment.lead is None else round(segment.lead, 3),
                        "aire_despues": None if segment.tail is None else round(segment.tail, 3),
                        "en_cuadro": segment.aligned, "pedido": segment.request.as_dict(),
                        "texto": None if segment.first_index is None else plain_text(plan.words[segment.first_index:segment.last_index + 1])}
                       for segment in plan.placed],
            "pausas": [{"entre": [number, number + 1], "segundos": round(gap, 3)} for number, gap in pauses(plan)],
            "pausas_entre_palabras": [pause.as_dict() for pause in plan.pauses],
            "movimiento_medido_en": plan.motion_source,
            "avisos_de_pausas": plan.pause_warnings,
            "muletillas": [{"tramo": number, "inicio": filler.start, "fin": filler.end,
                            "entre": [plan.words[filler.before_index].text, plan.words[filler.before_index + 1].text]}
                           for number, filler in plan.fillers],
            "dudosas": [{"palabra": word.text, "inicio": round(word.start, 2), "confianza": word.confidence}
                        for word in doubtful_words(plan)],
            "respiraciones": [{"tramo": number, "inicio": round(breath.start, 2), "fin": round(breath.end, 2),
                               "sobre_el_fondo_db": round(breath.excess_db, 1)} for number, breath in plan.breaths],
            "sonido": plan.cleanup.as_dict() if plan.cleanup else None,
            "avisos": plan.warnings})
    return document


def equivalent_command(options):
    quote = (lambda text: f'"{text}"') if os.name == "nt" else shlex.quote
    parts = ["python", quote(f"cutting/{PROGRAM}"), quote(options.crudo)]
    for request in options.requests:
        if isinstance(request, TextRequest):
            parts += ["--tramo", quote(request.start_text), quote(request.end_text)]
        else:
            parts += ["--tiempos", str(request.start), str(request.end)]
    for flag, value in (("--transcripcion", options.transcripcion), ("--salida", options.salida), ("--nombre", options.nombre)):
        if value:
            parts += [flag, quote(value)]
    if options.dejar_respiraciones:
        parts.append("--dejar-respiraciones")
    if options.bajar_fondo != DEFAULT_BACKGROUND_DB:
        parts += ["--bajar-fondo", f"{options.bajar_fondo:g}"]
    if options.quitar_ruido != DEFAULT_DENOISER:
        parts += ["--quitar-ruido", options.quitar_ruido]
    if options.loose:
        parts.append("--loose")
    for flag, value in (("--lead", options.lead), ("--tail", options.tail)):
        if value is not None:
            parts += [flag, f"{value:g}"]
    for before, after in options.keep_pause or []:
        parts += ["--keep-pause", quote(before), quote(after)]
    if options.keep_pauses:
        parts.append("--keep-pauses")
    for word in options.emphasis or []:
        parts += ["--emphasis", quote(word)]
    if options.continues:
        parts.append("--continues")
    if options.plan:
        parts.append("--plan")
    return " ".join(parts)


def main(arguments=None):
    install_signal_handlers()
    arguments = sys.argv[1:] if arguments is None else arguments
    reporter, json_mode, agent = make_reporter(arguments)
    options = paths = plan = None
    asked = False

    def failure(code, message, exit_code):
        return fail(reporter, json_mode, json_document(plan, paths, options), ERROR_CODES[code], message, exit_code, PROGRAM)

    try:
        options = build_parser().parse_args(arguments)
        if missing_inputs(options):
            if not prompting_allowed(options.no_input, agent, options.json):
                raise UsageError("faltan " + ", ".join(missing_inputs(options)))
            reporter.banner(f"{TOOL_NAME} · v{TOOL_VERSION}")
            ask_for_missing(options, reporter)
            asked = True
        elif reporter.color:
            reporter.banner(f"{TOOL_NAME} · v{TOOL_VERSION}")
        paths = resolve_paths(options)
        reporter.total_steps = 2 if options.plan else 4
        plan = build_plan(paths, options, reporter)
        if not options.plan:
            os.makedirs(paths.folder, exist_ok=True)
            render_plan(plan, paths, options, reporter, plain_progress=not reporter.color)
        reporter.stop()
    except (UsageError, TranscriptionError) as error:
        return failure("usage", f"{error}. Corré {PROGRAM} --help", EXIT_USAGE)
    except RequestError as error:
        return failure("request", f"no pude ubicar los tramos:\n{error}", EXIT_USAGE)
    except PlacementError as error:
        return failure("placement", f"no corté nada:\n{error}", EXIT_FAILED)
    except (MediaError, DenoiserError) as error:
        return failure("media", str(error), EXIT_FAILED)
    except RenderError as error:
        return failure("render", f"no se escribió el corte: {error}", EXIT_FAILED)
    except (KeyboardInterrupt, Interrupted) as interruption:
        ignore_second_interrupt()
        code = interruption.exit_code if isinstance(interruption, Interrupted) else EXIT_CANCELLED
        return failure("cancelled", "cancelado: no quedó nada a medias (el video se escribe entero o no se escribe)", code)

    if json_mode:
        print(json.dumps(json_document(plan, paths, options), ensure_ascii=False))
        return EXIT_OK
    print_plan(plan, paths, options, sys.stdout)
    message = (f"Plan de {len(plan.placed)} tramos ({_decimal(plan.duration, 1)} s): ningún corte se come una palabra"
               if options.plan else f"Corte listo: {len(plan.placed)} tramos, {_decimal(plan.duration, 1)} s, "
                                    "ningún corte se come una palabra")
    if plan.warnings:
        message += f" · sin quitar ruido: el modelo de arnndn no está listo ({INSTALL_COMMAND})"
    style = "aviso" if plan.fillers or plan.warnings else "ok"
    if agent:   # bajo un agente, una línea: el recuadro es decoración que se paga en tokens
        reporter.line(f"\n{SUMMARY_SYMBOLS[style]} {message}")
    else:
        reporter.box(message, style)
    if asked:
        reporter.line("$ Comando equivalente:", "dim")
        reporter.line(f"    {equivalent_command(options)}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
