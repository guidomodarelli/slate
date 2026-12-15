"""Lists the pauses between words of a raw file for Claude to review, and saves its mark (or the person's).

The second of the three layers (Guido, 03/12/2026: «sin inteligencia artificial, y al final revisás con inteligencia
artificial esos cortes, para que el usuario tenga que decidir menos todavía»): cut.py measures and classifies each
pause without AI; with this, Claude sees each one with its whole phrase, its signals, kind, confidence and any mark it
has, and leaves its own in <raw>.pause_marks.json (the project folder). The ids are the same as cut.py's and Reloop's:
they come from the raw file and the two words of the raw file's transcription, so a mark applies to any cut of that
raw file. The whole raw file is measured (not only the segments), and the motion always on the raw file.
"""
import json
import os
import sys
from datetime import datetime

import cutting_paths  # noqa: F401
from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402
from cli_support import decimal, display_path, fail, make_reporter  # noqa: E402
from cut_points import PlacedSegment, ignore_clicks, placement_masks  # noqa: E402
from cut_settings import EXIT_OK, EXIT_USAGE, TOOL_VERSION  # noqa: E402
from cut_words import TranscriptionError, load_precise_words  # noqa: E402
from inner_pauses import (DECIDER_LABELS, KIND_LABELS, MarksError, PauseOptions, find_pauses, load_marks,  # noqa: E402
                          normalized, resolve_marks, write_mark)
from pause_signals import MotionError, measure_motion  # noqa: E402
from reel_contracts import (PAUSE_CONFIDENCE_LOW, PAUSE_MARK_AUTHOR_KEY, PAUSE_MARK_DECISION_KEY,  # noqa: E402
                            PAUSE_MARK_DECISIONS, PAUSE_MARK_NEEDS_REVIEW_KEY, PAUSE_MARKS_SUFFIX, WORDS_SUFFIX,
                            relative_path)
from transcriber import voice_masks_from_analysis  # noqa: E402
from voice_analysis import analyze, load_mono  # noqa: E402

use_utf8_output()

PROGRAM = "review_pauses.py"
DESCRIPTION = ("Lista las pausas entre palabras de un crudo para que Claude las revise, y guarda su marca "
               "(o la de la persona).")
CONTEXT_WORDS = 8
EXIT_MARK_REFUSED = 1
EPILOG = f"""ejemplos:
  python cutting/{PROGRAM} "2 Crudos/skill/IMG_5064.MOV" --transcripcion "3 Editados/skill/IMG_5064.words.json"
  python cutting/{PROGRAM} "2 Crudos/skill/IMG_5064.MOV" --transcripcion "3 Editados/skill/IMG_5064.words.json" \\
      --mark p8e9e40 shorten --author claude
  python cutting/{PROGRAM} "2 Crudos/skill/IMG_5082.MOV" --transcripcion "3 Editados/skill/IMG_5082.words.json" \\
      --mark p145405 keep --author claude --needs-review --note "¿ceba el mate o piensa?"

marcas (en <carpeta de la transcripción>/<crudo>{PAUSE_MARKS_SUFFIX}, o en --salida):
  keep     respetar la pausa tal cual
  shorten  achicarla a una micropausa
  ok       la clasificación está bien
  La marca de la persona gana sobre la de Claude, y Claude nunca pisa una de la persona. --needs-review deja la
  pausa para que la decida la persona (en Reloop, o en el borrador). El id puede ir corto (los primeros caracteres).

códigos de salida:
  0    listado o marca guardada
  1    la marca no se guardó (Claude no pisa una marca de la persona)
  2    uso incorrecto: falta el crudo o la transcripción, el id no existe o es ambiguo
"""


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=DESCRIPTION, epilog=EPILOG)
    parser.add_argument("crudo", metavar="CRUDO", help="el video del que sale la voz (el movimiento se mide en él)")
    parser.add_argument("--transcripcion", metavar="WORDS", required=True,
                        help="su transcripción precisa (transcription/transcribe.py)")
    parser.add_argument("--salida", metavar="CARPETA",
                        help="la carpeta de cortes del proyecto, donde van las marcas (por defecto, la de la transcripción)")
    parser.add_argument("--emphasis", action="append", default=[], metavar="PALABRA",
                        help="palabra clave, como en cut.py (repetible)")
    parser.add_argument("--mark", nargs=2, metavar=("ID", "DECISION"),
                        help=f"guarda una marca: {', '.join(PAUSE_MARK_DECISIONS)}")
    parser.add_argument("--author", metavar="QUIEN", help="quién marca: claude o el nombre de la persona (con --mark)")
    parser.add_argument("--needs-review", action="store_true", help="le toca decidir a la persona (con --mark)")
    parser.add_argument("--note", metavar="TEXTO", help="por qué (con --mark)")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON en stdout")
    add_standard_options(parser, PROGRAM, TOOL_VERSION)
    return parser


def marks_path_for(options):
    folder = options.salida or os.path.dirname(os.path.abspath(options.transcripcion))
    return os.path.join(folder, os.path.splitext(os.path.basename(options.crudo))[0] + PAUSE_MARKS_SUFFIX)


def raw_pauses(raw_path, words, marks, emphasis_words=()):
    """(the whole raw file's pauses, classified and decided; where the motion was measured, or None)."""
    samples = load_mono(raw_path)
    analysis = analyze(samples)
    masks = ignore_clicks(placement_masks(voice_masks_from_analysis(analysis)))
    whole = [PlacedSegment(0.0, words[-1].end, None, 0, len(words) - 1)] if words else []
    try:
        motion, source = measure_motion(raw_path), raw_path
    except MotionError:
        motion, source = None, None
    settings = PauseOptions(emphasis_words=tuple(emphasis_words), marks=resolve_marks(marks))
    return find_pauses(words, whole, masks, os.path.basename(raw_path), analysis, samples, motion, settings), source


def context(words, pause):
    """The phrase around the pause, with the pause marked «‖»."""
    first = max(0, pause.before_index - CONTEXT_WORDS + 1)
    last = min(len(words), pause.after_index + CONTEXT_WORDS)
    before = " ".join(word.text for word in words[first:pause.after_index])
    after = " ".join(word.text for word in words[pause.after_index:last])
    return f"{'… ' if first else ''}{before} ‖ {after}{' …' if last < len(words) else ''}"


def find_pause_id(pauses, prefix):
    matches = [pause.id for pause in pauses if pause.id.startswith(prefix)]
    if len(matches) != 1:
        known = ", ".join(pause.id for pause in pauses) or "ninguna"
        raise UsageError(f"el id «{prefix}» {'no es de ninguna pausa' if not matches else 'es de varias'} de este "
                         f"crudo (las pausas son: {known})")
    return matches[0]


def item(words, pause, marks):
    person, claude = marks.get(pause.id, (None, None))
    return dict(pause.as_dict(), contexto=context(words, pause), marca_de_la_persona=person, marca_de_claude=claude)


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    reporter, json_mode, _ = make_reporter(arguments, total_steps=1)
    document = {"ok": True, "version": TOOL_VERSION}
    try:
        options = build_parser().parse_args(arguments)
        if not os.path.isfile(options.crudo):
            raise UsageError(f"no encuentro el crudo «{options.crudo}»")
        if not options.transcripcion.endswith(WORDS_SUFFIX) or not os.path.isfile(options.transcripcion):
            raise UsageError(f"no encuentro la transcripción «{options.transcripcion}» (un {WORDS_SUFFIX})")
        if options.mark and not options.author:
            raise UsageError("--mark necesita --author (claude o el nombre de la persona)")
        if options.mark and options.mark[1] not in PAUSE_MARK_DECISIONS:
            raise UsageError(f"la decisión «{options.mark[1]}» no existe: usá {', '.join(PAUSE_MARK_DECISIONS)}")
        words = load_precise_words(options.transcripcion)
        path = marks_path_for(options)
        marks = load_marks(path)
        reporter.step("Midiendo las pausas del crudo")
        pauses, source = raw_pauses(options.crudo, words, marks, [normalized(word) for word in options.emphasis])
        reporter.stop()
        if options.mark:
            mark_id = find_pause_id(pauses, options.mark[0])
            relative_source = relative_path(options.crudo, os.path.dirname(os.path.abspath(path)))
            mark = write_mark(path, relative_source, mark_id, options.mark[1], options.author,
                              datetime.now().astimezone().isoformat(timespec="seconds"), options.needs_review,
                              options.note)
            if json_mode:
                print(json.dumps(dict(document, marca=mark, archivo=path), ensure_ascii=False))
            else:
                reporter.line(f"✔ marca guardada: {mark_id} → {mark[PAUSE_MARK_DECISION_KEY]} ({mark[PAUSE_MARK_AUTHOR_KEY]}"
                              f"{', para que decida la persona' if mark[PAUSE_MARK_NEEDS_REVIEW_KEY] else ''}) en "
                              f"{display_path(path)}", "ok")
            return EXIT_OK
    except (UsageError, TranscriptionError) as error:
        return fail(reporter, json_mode, document, "uso", f"{error}. Corré {PROGRAM} --help", EXIT_USAGE, PROGRAM)
    except MarksError as error:
        return fail(reporter, json_mode, document, "marca", str(error), EXIT_MARK_REFUSED, PROGRAM)
    resolved = resolve_marks(marks)
    items = [item(words, pause, resolved) for pause in pauses]
    if json_mode:
        print(json.dumps(dict(document, crudo=options.crudo, movimiento_medido_en=source, marcas=path, pausas=items),
                         ensure_ascii=False))
        return EXIT_OK
    for pause, entry in zip(pauses, items):
        flag = "⚠" if pause.confidence == PAUSE_CONFIDENCE_LOW else "·"
        print(f"{flag} [{pause.id}] {decimal(pause.start)} s, {decimal(pause.duration)} s · {KIND_LABELS[pause.kind]} "
              f"({DECIDER_LABELS[pause.decided_by]}) · {entry['contexto']}")
        print(f"    {'; '.join(pause.reasons)}")
        signals = ", ".join(f"{key}={value:.2f}" if isinstance(value, float) else f"{key}={value}"
                            for key, value in pause.signals.items() if value not in (None, False))
        print(f"    señales: {signals or 'ninguna'}")
        if pause.confidence_reasons:
            print(f"    confianza baja: {'; '.join(pause.confidence_reasons)}")
        for label, mark in (("persona", entry["marca_de_la_persona"]), ("Claude", entry["marca_de_claude"])):
            if mark:
                print(f"    marca de {label}: {mark[PAUSE_MARK_DECISION_KEY]}"
                      f"{' (para revisar)' if mark.get(PAUSE_MARK_NEEDS_REVIEW_KEY) else ''}")
    low = sum(pause.confidence == PAUSE_CONFIDENCE_LOW for pause in pauses)
    motion_note = f"movimiento medido en «{os.path.basename(source)}»" if source else "sin medir el movimiento"
    reporter.line(f"{'⚠' if low else '✔'} {len(pauses)} pausa(s), {low} con confianza baja · {motion_note} · marcas en "
                  f"{display_path(path)}", "aviso" if low else "ok")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
