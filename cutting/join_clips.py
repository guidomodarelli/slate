"""Joins clips already cut with cutting/cut.py into a single video, in the given order, with its cuts list.

It is for reels recorded as many separate clips (one clip per sentence, different takes): each clip is cut with cut.py
and this command joins them. The joined video is edited (kinetic engine or reel.py) like any cut, and the verifier
checks every cut of every clip against its raw file, and every join. The clips are not touched.
"""
import json
import os
import sys

import cutting_paths  # noqa: F401
from cli_common import (SpanishParser, UsageError, add_standard_options, prompting_allowed,  # noqa: E402
                        use_utf8_output)
from cli_support import (Interrupted, decimal, display_path, fail, ignore_second_interrupt,  # noqa: E402
                         install_signal_handlers, make_reporter)
from clip_join import ClipJoinError, ClipPiece, join_clips, parse_frame_rate  # noqa: E402
from cut_settings import (CLIPS_TOOL_NAME, CLIPS_TOOL_VERSION, EXIT_CANCELLED, EXIT_FAILED, EXIT_OK,  # noqa: E402
                          EXIT_USAGE, PICTURE_END_MARGIN_SECONDS, PICTURE_FROM_END)
from terminal_report import SYMBOLS as SUMMARY_SYMBOLS  # noqa: E402

use_utf8_output()

PROGRAM = "join_clips.py"
DESCRIPTION = "Une clips ya cortados con cutting/cut.py en un solo video, en el orden que pasás, con su lista de cortes."
TOTAL_STEPS = 3
EPILOG = f"""ejemplos:
  python cutting/{PROGRAM} "3 Editados/skill/cortes/IMG_5028_cut.mp4" "3 Editados/skill/cortes/IMG_5022_cut.mp4" \\
      "3 Editados/skill/cortes/IMG_5052_cut.mp4" "3 Editados/skill/cortes/IMG_5053_cut.mp4" \\
      --output "3 Editados/skill/cortes/skill_cut.mp4" --picture 3 "2 Crudos/skill/IMG_5050.MOV" {PICTURE_FROM_END}

  La pieza 3 muestra la imagen de IMG_5050.MOV (una toma sin voz) con la voz de IMG_5052_cut.mp4.

los clips:
  Cada CLIP es un video cortado con cutting/cut.py, con su lista de cortes (<clip>.cuts.json) y su transcripción
  (<clip>.words.json) al lado. Van en el orden en que los pasás; uno repetido también vale.
  Para que cada unión vaya al ras, cortá todos los clips menos el último con cut.py --continues (el último deja el
  aire del final del video).

--picture POSICION VIDEO [DESDE]
  La pieza número POSICION (contando desde 1) muestra la imagen de VIDEO en vez de la de su clip, con la voz del clip.
  DESDE es el segundo de VIDEO desde el que se toma (por defecto 0); «{PICTURE_FROM_END}» toma el último tramo, el
  que termina {decimal(PICTURE_END_MARGIN_SECONDS)} s antes del final. Si VIDEO es HDR de iPhone, pasa a SDR como en
  el corte. Se puede repetir, una vez por pieza.

cuadros por segundo y sonido:
  Todas las piezas pasan a los cuadros por segundo del primer clip (o a los de --fps): un clip a 59,94 y otros a 60
  se unen sin problema. El sonido de cada pieza se completa o se recorta justo a lo que dura su imagen, así la voz no
  se corre. El volumen no se toca (lo normaliza el motor al renderizar el reel).

qué escribe (con el nombre de --output):
  <output>.mp4         el video unido
  <output>.cuts.json   la lista de cortes: una pieza por clip, con su crudo (el de la voz), sus tramos y lo que
                       dura en el video (la lee el verificador; si todos salen del mismo crudo, la forma de siempre)
  <output>.words.json  las palabras de cada clip corridas a su lugar (para el motor, reel.py y reloop.py upload)
  <output>.txt         el texto

códigos de salida:
  0    video unido
  1    no se pudo unir (un clip sin sonido, sin lista de cortes o sin transcripción, ffmpeg falló)
  2    uso incorrecto (faltan clips o --output, --picture mal escrito, o la salida ya existe: usá --force)
  130  cancelado (no queda nada a medias)
"""


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=DESCRIPTION, epilog=EPILOG)
    parser.add_argument("clips", metavar="CLIP", nargs="*", help="los clips cortados con cut.py, en orden")
    parser.add_argument("--output", metavar="VIDEO", help="el video que se arma (por ejemplo skill_cut.mp4)")
    parser.add_argument("--picture", nargs="+", action="append", default=[], metavar=("POSICION VIDEO", "DESDE"),
                        help=f"la pieza POSICION muestra la imagen de VIDEO con la voz de su clip, desde el segundo "
                             f"DESDE (por defecto 0; «{PICTURE_FROM_END}»: el último tramo). Repetible")
    parser.add_argument("--fps", metavar="CUADROS", help="cuadros por segundo del video (por defecto, los del primer clip; "
                                                         "acepta 60, 59.94 o 60000/1001)")
    parser.add_argument("-f", "--force", action="store_true", help="reemplaza la salida si ya existe")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON en stdout (para scripts y agentes)")
    parser.add_argument("--no-input", action="store_true", help="nunca preguntar: si falta algo, sale con 2")
    add_standard_options(parser, PROGRAM, CLIPS_TOOL_VERSION)
    return parser


def parse_picture_option(values, clip_count):
    """(0-based position, video, start) of one --picture. start is None for «final». UsageError if it is malformed."""
    if len(values) not in (2, 3):
        raise UsageError("--picture va con POSICION VIDEO y, si querés, DESDE (por ejemplo --picture 8 IMG_5050.MOV final)")
    position_text, video = values[0], values[1]
    try:
        position = int(position_text)
    except ValueError as error:
        raise UsageError(f"en --picture, la posición tiene que ser un número de pieza (vino «{position_text}»)") from error
    if not 1 <= position <= clip_count:
        raise UsageError(f"en --picture, la posición {position} no existe: hay {clip_count} clips (se cuenta desde 1)")
    if len(values) == 2:
        return position - 1, video, 0.0
    start_text = values[2].strip().lower()
    if start_text == PICTURE_FROM_END:
        return position - 1, video, None
    try:
        start = float(start_text.replace(",", "."))
    except ValueError as error:
        raise UsageError(f"en --picture, DESDE tiene que ser un segundo (por ejemplo 1,5) o «{PICTURE_FROM_END}» "
                         f"(vino «{values[2]}»)") from error
    if start < 0:
        raise UsageError("en --picture, DESDE no puede ser negativo")
    return position - 1, video, start


def build_pieces(options):
    """The pieces of the video (ClipPiece), with the pictures of --picture. UsageError if a piece has two pictures."""
    pictures = {}
    for values in options.picture:
        index, video, start = parse_picture_option(values, len(options.clips))
        if index in pictures:
            raise UsageError(f"la pieza {index + 1} tiene más de un --picture: dejá uno solo")
        pictures[index] = (video, start)
    return [ClipPiece(clip, *pictures[index]) if index in pictures else ClipPiece(clip)
            for index, clip in enumerate(options.clips)]


def _ask(question):
    sys.stderr.write(question)
    sys.stderr.flush()
    answer = sys.stdin.readline()
    if not answer:
        raise UsageError("se cerró la entrada antes de terminar")
    return answer.strip().strip("\"'")


def ask_for_missing(options, reporter):
    """With a person at the terminal: asks for the missing clips and output (Ctrl+C cancels)."""
    while not options.clips:
        while True:   # one clip per line, until an empty one
            path = _ask(f"Clip {len(options.clips) + 1} (arrastralo acá; Enter para terminar): ")
            if not path:
                break
            if os.path.isfile(path):
                options.clips.append(path)
            else:
                reporter.line(f"✘ no encuentro «{path}»: probá de nuevo", "error")
        if not options.clips:
            reporter.line("✘ hace falta al menos un clip", "error")
    while not options.output:
        options.output = _ask("¿Cómo se llama el video unido? (ruta del .mp4): ")
    reporter.line(f"✓ {len(options.clips)} clips › {options.output}", "ok")


def missing_inputs(options):
    return (["CLIP"] if not options.clips else []) + (["--output"] if not options.output else [])


def json_document(result=None):
    document = {"ok": True, "version": CLIPS_TOOL_VERSION}
    if result is not None:
        document.update({"video": result.outputs["video"], "lista": result.outputs["cuts"],
                         "transcripcion": result.outputs["words"], "texto": result.outputs["txt"],
                         "duracion": round(result.duration, 3), "cuadros_por_segundo": str(result.fps),
                         "palabras": result.words, "cortes_verificables": result.verifiable,
                         "piezas": result.pieces, "avisos": result.warnings})
    return document


def main(arguments=None):
    install_signal_handlers()
    arguments = sys.argv[1:] if arguments is None else arguments
    reporter, json_mode, agent = make_reporter(arguments, TOTAL_STEPS)
    try:
        options = build_parser().parse_args(arguments)
        if missing_inputs(options):
            if not prompting_allowed(options.no_input, agent, options.json):
                raise UsageError("faltan " + " y ".join(missing_inputs(options)))
            reporter.banner(f"{CLIPS_TOOL_NAME} · v{CLIPS_TOOL_VERSION}")
            ask_for_missing(options, reporter)
        elif reporter.color:
            reporter.banner(f"{CLIPS_TOOL_NAME} · v{CLIPS_TOOL_VERSION}")
        try:
            fps = parse_frame_rate(options.fps) if options.fps else None
        except (ValueError, ZeroDivisionError) as error:
            raise UsageError(f"--fps tiene que ser un número de cuadros por segundo (vino «{options.fps}»)") from error
        result = join_clips(build_pieces(options), options.output, fps, options.force, reporter.step)
        reporter.stop()
    except UsageError as error:
        return fail(reporter, json_mode, json_document(), "uso", f"{error}. Corré {PROGRAM} --help", EXIT_USAGE, PROGRAM)
    except ClipJoinError as error:
        exit_code = EXIT_USAGE if error.usage else EXIT_FAILED
        return fail(reporter, json_mode, json_document(), "union", str(error), exit_code, PROGRAM)
    except (KeyboardInterrupt, Interrupted) as interruption:
        ignore_second_interrupt()
        code = interruption.exit_code if isinstance(interruption, Interrupted) else EXIT_CANCELLED
        return fail(reporter, json_mode, json_document(), "cancelado", "cancelado: no quedó nada a medias", code, PROGRAM)

    if json_mode:
        print(json.dumps(json_document(result), ensure_ascii=False))
        return EXIT_OK
    print(display_path(result.outputs["video"]))
    for warning in result.warnings:
        reporter.line(f"{SUMMARY_SYMBOLS['aviso']} {warning}", "aviso")
    swapped = sum(1 for piece in result.pieces if piece["imagen"])
    detail = f", {swapped} con la imagen de otro video" if swapped else ""
    checked = ("el verificador revisa cada corte de cada clip" if result.verifiable
               else "ojo: hay clips sin cortes verificables")
    message = (f"Video unido: {len(result.pieces)} clips{detail}, {decimal(result.duration, 1)} s a {result.fps} cuadros "
               f"por segundo; {checked}")
    style = "aviso" if result.warnings else "ok"
    if agent:   # under an agent, one line: the box is decoration paid for in tokens
        reporter.line(f"{SUMMARY_SYMBOLS[style]} {message}")
    else:
        reporter.box(message, style)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
