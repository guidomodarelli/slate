"""Deja al lado de un reel la lista de cortes del video cortado que usó (<reel>.cuts.json), con las rutas reescritas.

Es el paso que le falta a `reel.py` del kit (estilo ekia): el motor kinético la copia solo, `reel.py` no. Como
`reel.py` no recorta (dibuja sobre el video entero), los tramos del reel son los del corte. Si el reel dura distinto
que el corte, no es ese corte y no se escribe nada.
"""
import json
import os
import sys

import cutting_paths  # noqa: F401
from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402
from cli_support import display_path, decimal, fail, make_reporter  # noqa: E402
from checks import probe_video  # noqa: E402
from cut_manifest import ManifestError, attach_to_reel, same_file  # noqa: E402
from cut_settings import EXIT_FAILED, EXIT_OK, EXIT_USAGE, TOOL_VERSION  # noqa: E402

use_utf8_output()

PROGRAM = "attach_cuts.py"
CONFIG_SUFFIX = ".config.json"
CONFIG_INPUT_KEY = "input"
# reel.py dibuja int(duración × 25) cuadros: el reel puede quedar hasta un cuadro más corto que el corte
MAX_DURATION_DIFFERENCE_SECONDS = 0.1
EPILOG = f"""ejemplos:
  python cutting/{PROGRAM} "3 Editados/clip/v1/reel_v1.mp4" --corte "3 Editados/clip/cortes/clip_cut.mp4"
  python cutting/{PROGRAM} "3 Editados/clip/v1/reel_v1.mp4"     (toma el «input» de reel_v1.config.json)

códigos de salida:
  0    lista escrita (o ya estaba igual)
  1    el reel no dura lo mismo que el corte, o el corte no tiene lista
  2    uso incorrecto: falta el reel o el corte, o el reel ya tiene otra lista (usá --force)
"""


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], epilog=EPILOG)
    parser.add_argument("reel", metavar="REEL", help="el reel renderizado (reel_v1.mp4)")
    parser.add_argument("--corte", metavar="VIDEO",
                        help="el video cortado que usó el reel (por defecto, el «input» de <reel>.config.json)")
    parser.add_argument("-f", "--force", action="store_true", help="reemplaza una lista distinta que ya esté al lado del reel")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON en stdout")
    add_standard_options(parser, PROGRAM, TOOL_VERSION)
    return parser


def cut_from_config(reel_path):
    """El «input» del config de reel.py que está al lado del reel (reel_v1.config.json), o None."""
    config_path = os.path.splitext(reel_path)[0] + CONFIG_SUFFIX
    if not os.path.exists(config_path):
        return None
    with open(config_path, encoding="utf-8") as config_file:
        value = json.load(config_file).get(CONFIG_INPUT_KEY)
    if not value:
        return None
    return value if os.path.isabs(value) else os.path.join(os.path.dirname(os.path.abspath(reel_path)), value)


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    reporter, json_mode, _ = make_reporter(arguments)
    document = {"ok": True, "version": TOOL_VERSION}
    try:
        options = build_parser().parse_args(arguments)
        if not os.path.isfile(options.reel):
            raise UsageError(f"no encuentro el reel «{options.reel}»")
        cut = options.corte or cut_from_config(options.reel)
        if not cut:
            raise UsageError("falta --corte (el video cortado que usó el reel); tampoco hay un <reel>.config.json con «input»")
        if not os.path.isfile(cut):
            raise UsageError(f"no encuentro el video cortado «{cut}»")
        if same_file(options.reel, cut):
            raise UsageError("el reel y el corte son el mismo archivo: la lista del reel pisaría la del corte")
        reel_seconds, cut_seconds = probe_video(options.reel)["duration"], probe_video(cut)["duration"]
        if abs(reel_seconds - cut_seconds) > MAX_DURATION_DIFFERENCE_SECONDS:
            return fail(reporter, json_mode, document, "duracion",
                        f"el reel dura {decimal(reel_seconds)} s y el corte {decimal(cut_seconds)} s: no es ese corte (o el "
                        "reel se recortó después) y su lista no serviría. No escribí nada", EXIT_FAILED, PROGRAM)
        target, source = attach_to_reel(options.reel, cut, options.force)
    except UsageError as error:
        return fail(reporter, json_mode, document, "uso", f"{error}. Corré {PROGRAM} --help", EXIT_USAGE, PROGRAM)
    except ManifestError as error:
        exit_code = EXIT_USAGE if "--force" in str(error) else EXIT_FAILED
        return fail(reporter, json_mode, document, "lista", str(error), exit_code, PROGRAM)
    document.update({"lista": target, "desde": source})
    if json_mode:
        print(json.dumps(document, ensure_ascii=False))
    else:
        print(display_path(target))
        reporter.line(f"✔ lista de cortes de {os.path.basename(source)} al lado de {os.path.basename(options.reel)}", "ok")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
