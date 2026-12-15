"""Une piezas ya renderizadas en un reel (un gancho y el cuerpo), con su lista de cortes, su layout y su transcripción.

Es para los videos con varios ganchos grabados (AGENTS.md, «Videos con varios ganchos»): cada gancho y el cuerpo se
cortan y se renderizan por separado, una sola vez, y este comando arma un reel por gancho. El reel unido se verifica
(verification/verify_reel.py) y se sube a Reloop como cualquier otro. Las piezas no se tocan.
"""
import json
import os
import sys

import cutting_paths  # noqa: F401
from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402
from cli_support import (Interrupted, decimal, display_path, fail, ignore_second_interrupt,  # noqa: E402
                         install_signal_handlers, make_reporter)
from cut_settings import (EXIT_CANCELLED, EXIT_FAILED, EXIT_OK, EXIT_USAGE, JOIN_TOOL_NAME,  # noqa: E402
                          JOIN_TOOL_VERSION)
from piece_join import JoinError, join_pieces  # noqa: E402
from terminal_report import SYMBOLS as SUMMARY_SYMBOLS  # noqa: E402

use_utf8_output()

PROGRAM = "join_pieces.py"
TOTAL_STEPS = 3
EPILOG = f"""ejemplos:
  python cutting/{PROGRAM} "3 Editados/clip/pieces/v1/hook1_v1.mp4" "3 Editados/clip/pieces/v1/body_v1.mp4" \\
      --salida "3 Editados/clip/h1/v1/reel_h1_v1.mp4" \\
      --transcripcion "3 Editados/clip/cortes/clip_hook1_cut.words.json" "3 Editados/clip/cortes/clip_body_cut.words.json"

qué deja al lado del reel:
  <reel>.cuts.json     los tramos del crudo de todas las piezas, en orden (lo pide el verificador y el hook de subida)
  <reel>.layout.json   dónde quedó cada texto y gráfico, si todas las piezas lo traen (lo usa el verificador)
  <reel>.sound.json    los destellos, efectos de sonido y música de cada pieza, si todas lo traen (lo usa el verificador)
  <reel>.words.json    las palabras corridas a su lugar, si están (para reloop.py upload --transcript)

códigos de salida:
  0    reel unido
  1    no se pudo unir (piezas de otro tamaño, sin sonido, sin lista de cortes, ffmpeg falló)
  2    uso incorrecto (faltan piezas o --salida, o el reel ya existe: usá --force)
  130  cancelado (no queda nada a medias)
"""


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], epilog=EPILOG)
    parser.add_argument("piezas", metavar="PIEZA", nargs="+", help="las piezas renderizadas, en orden (gancho, cuerpo…)")
    parser.add_argument("--salida", metavar="REEL", required=True, help="el reel que se arma (reel_h1_v1.mp4)")
    parser.add_argument("--transcripcion", metavar="WORDS", nargs="+",
                        help="la transcripción de cada pieza, en el mismo orden (por defecto, <pieza>.words.json)")
    parser.add_argument("-f", "--force", action="store_true", help="reemplaza un reel que ya existe con ese nombre")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON en stdout")
    add_standard_options(parser, PROGRAM, JOIN_TOOL_VERSION)
    return parser


def main(arguments=None):
    install_signal_handlers()
    arguments = sys.argv[1:] if arguments is None else arguments
    reporter, json_mode, agent = make_reporter(arguments, TOTAL_STEPS)
    document = {"ok": True, "version": JOIN_TOOL_VERSION}
    try:
        options = build_parser().parse_args(arguments)
        if reporter.color:
            reporter.banner(f"{JOIN_TOOL_NAME} · v{JOIN_TOOL_VERSION}")
        result = join_pieces(options.piezas, options.salida, options.transcripcion, options.force, reporter.step)
        reporter.stop()
    except UsageError as error:
        return fail(reporter, json_mode, document, "uso", f"{error}. Corré {PROGRAM} --help", EXIT_USAGE, PROGRAM)
    except JoinError as error:
        message = str(error)
        exit_code = EXIT_USAGE if "--force" in message or "--salida" in message or "al menos dos" in message else EXIT_FAILED
        return fail(reporter, json_mode, document, "union", message, exit_code, PROGRAM)
    except (KeyboardInterrupt, Interrupted) as interruption:
        ignore_second_interrupt()
        code = interruption.exit_code if isinstance(interruption, Interrupted) else EXIT_CANCELLED
        return fail(reporter, json_mode, document, "cancelado", "cancelado: no quedó nada a medias", code, PROGRAM)

    document.update({"reel": result.video, "lista": result.cuts, "layout": result.layout, "transcripcion": result.words,
                     "sonido": result.sound, "duracion": round(result.duration, 3), "tramos": result.segments, "avisos": result.warnings,
                     "volumen": result.loudness})
    if json_mode:
        print(json.dumps(document, ensure_ascii=False))
        return EXIT_OK
    print(display_path(result.video))
    for warning in result.warnings:
        reporter.line(f"{SUMMARY_SYMBOLS['aviso']} {warning}", "aviso")
    message = (f"Reel unido: {len(options.piezas)} piezas, {decimal(result.duration, 1)} s, {result.segments} tramos del "
               f"crudo; volumen {result.loudness}. Verificalo antes de mostrarlo")
    style = "aviso" if result.warnings else "ok"
    if agent:   # bajo un agente, una línea: el recuadro es decoración que se paga en tokens
        reporter.line(f"{SUMMARY_SYMBOLS[style]} {message}")
    else:
        reporter.box(message, style)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
