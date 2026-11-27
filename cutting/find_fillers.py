"""Lista la voz sin transcribir entre dos palabras del crudo (muletillas que el modelo no escribe, como los «eh»).

Para el borrador, antes de cortar: cada una con su tiempo y entre qué palabras está. Para sacar una, el tramo termina
en la palabra de antes y el siguiente empieza en la de después (cutting/cut.py --tramo … --tramo …).
"""
import json
import os
import sys

import cutting_paths  # noqa: F401
from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402
from cli_support import decimal, fail, make_reporter  # noqa: E402
from cut_points import ignore_clicks  # noqa: E402
from cut_settings import EXIT_OK, EXIT_USAGE, MIN_FILLER_SECONDS, TOOL_VERSION  # noqa: E402
from cut_words import TranscriptionError, load_precise_words  # noqa: E402
from fillers import find_fillers  # noqa: E402
from thresholds import WORDS_SUFFIX  # noqa: E402
from transcriber import voice_masks_from_analysis  # noqa: E402
from voice_analysis import analyze, load_mono  # noqa: E402

use_utf8_output()

PROGRAM = "find_fillers.py"
EPILOG = f"""ejemplos:
  python cutting/{PROGRAM} "2 Crudos/clip.MP4" --transcripcion "3 Editados/clip/clip.words.json"

códigos de salida:
  0    listado (aunque no haya ninguna)
  2    uso incorrecto: falta el crudo o la transcripción precisa
"""


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], epilog=EPILOG)
    parser.add_argument("crudo", metavar="CRUDO", help="el video o audio")
    parser.add_argument("--transcripcion", metavar="WORDS", required=True,
                        help="su transcripción precisa (transcription/transcribe.py)")
    parser.add_argument("--minimo", type=float, default=MIN_FILLER_SECONDS, metavar="SEGUNDOS",
                        help=f"largo mínimo de la voz sin transcribir (por defecto {decimal(MIN_FILLER_SECONDS)} s)")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON en stdout")
    add_standard_options(parser, PROGRAM, TOOL_VERSION)
    return parser


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    reporter, json_mode, _ = make_reporter(arguments, total_steps=1)
    document = {"ok": True, "version": TOOL_VERSION}
    try:
        options = build_parser().parse_args(arguments)
        if not os.path.isfile(options.crudo):
            raise UsageError(f"no encuentro «{options.crudo}»")
        if not options.transcripcion.endswith(WORDS_SUFFIX) or not os.path.isfile(options.transcripcion):
            raise UsageError(f"no encuentro la transcripción «{options.transcripcion}» (un {WORDS_SUFFIX})")
        words = load_precise_words(options.transcripcion)
        reporter.step("Buscando voz entre las palabras")
        masks = ignore_clicks(voice_masks_from_analysis(analyze(load_mono(options.crudo))))
        fillers = find_fillers(words, masks.speech, options.minimo)
        reporter.stop()
    except (UsageError, TranscriptionError) as error:
        return fail(reporter, json_mode, document, "uso", f"{error}. Corré {PROGRAM} --help", EXIT_USAGE, PROGRAM)
    items = [{"inicio": filler.start, "fin": filler.end, "segundos": round(filler.duration, 2),
              "entre": [words[filler.before_index].text, words[filler.before_index + 1].text]} for filler in fillers]
    if json_mode:
        print(json.dumps(dict(document, muletillas=items), ensure_ascii=False))
        return EXIT_OK
    for item in items:
        print(f"{decimal(item['inicio'])}–{decimal(item['fin'])} s ({decimal(item['segundos'])} s) entre «{item['entre'][0]}» "
              f"y «{item['entre'][1]}»")
    reporter.line(f"{'⚠' if items else '✔'} {len(items)} lugar(es) con voz sin transcribir"
                  + (": escuchalos o marcalos en el borrador" if items else ""), "aviso" if items else "ok")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
