"""Transcribe a raw recording and render one verifiable cut in a separate project folder."""
from collections import Counter
from pathlib import Path
import io
import sys

# The existing Slate scripts add their sibling directories before the kit. Restore
# the caller's search order so its next import of transcribe still resolves to the kit.
_caller_paths = sys.path.copy()
try:
    from . import cutting_paths  # noqa: F401 - the engine's shared voice, verification and kit modules.
    from . import cut
    from .action_review import review_action_pauses
    from .take_selection import choose_takes
    from checks import ERROR, check_ending, probe_video
    from cli_common import UsageError
    from cut_manifest import default_base, output_paths, same_file
    from cut_settings import MIN_LEAD_BEFORE_VOICE_SECONDS, NO_DENOISER
    from cut_words import load_precise_words, to_json_items
    from director.music_detection import contains_music
    from segment_requests import TextRequest, TimeRequest, tokenize
    from terminal_report import Reporter
    from transcriber import output_paths as transcript_paths
    from transcription import transcribe
finally:
    sys.path[:] = _caller_paths + [path for path in sys.path if path not in _caller_paths]
    del _caller_paths


class NoSpeechError(ValueError):
    """The recording has no spoken words to edit."""


def _transcribe(source, folder, profile, reporter):
    paths = [*transcript_paths(source, folder).values(), *output_paths(folder, default_base(source)).values()]
    if same_file(folder, source.parent) or any(Path(path).exists() for path in paths):
        raise ValueError(f"Usá una carpeta de trabajo nueva para «{source.name}». "
                         "La carpeta del crudo y las ediciones anteriores se conservan.")
    options = transcribe.build_parser().parse_args([str(source), "--salida", str(folder)])
    transcribe.validate(options)
    run = transcribe.Run()
    run.person, run.person_origin = transcribe.resolve_person(profile, str(folder))
    transcribe.transcribe_all(options, reporter, run, plain_progress=False)
    if run.failed:
        _, error = run.failed[0]
        raise RuntimeError(f"No se pudo transcribir «{source.name}» con Parakeet. {error}") from error
    transcript = run.done[0]
    if not transcript.words:
        raise NoSpeechError(f"No hay palabras reconocibles en «{source.name}». Usá edición sin diálogo.")
    return transcript, run.glossary_problems


def _continuous_ranges(spans):
    """Only a discarded word separates requests. A pause alone still needs the motion and voice checks."""
    ranges = []
    for first, last in spans:
        if ranges and ranges[-1][1] + 1 == first:
            ranges[-1] = ranges[-1][0], last
        else:
            ranges.append((first, last))
    return ranges


def _requests(words, spans):
    """Address each kept range by the occurrence of its first and last token, including glossary merges."""
    tokens, owners = tokenize(words)
    starts = {}
    for position, owner in enumerate(owners):
        starts.setdefault(owner, position)
    occurrences = Counter()
    requests = []
    offset = 0
    for first, last in _continuous_ranges(spans):
        if first not in starts or last not in starts:
            raise ValueError(f"El tramo de la palabra {first} a {last} empieza o termina sin texto legible.")
        start, end = starts[first], starts[last]
        occurrences.update(tokens[offset:start + 1])
        offset = start + 1
        first_count = occurrences[tokens[start]]
        last_count = tokens[start:end + 1].count(tokens[end])
        requests.append(TextRequest(f"{tokens[start]} [{first_count}]", f"{tokens[end]} [{last_count}]"))
    return requests


def prepare_cut(model, source, folder, *, profile=None, progress=None, continues=False):
    """Produce a verified video, transcript and manifest. Returned paths are absolute.

    The caller supplies an isolated output folder per raw file. A following clip needs
    continues=True so cut.py can keep its outgoing transition tight.
    """
    source, folder = Path(source).resolve(), Path(folder).resolve()
    reporter = Reporter(io.StringIO(), force_plain=True)
    if progress:
        progress(f"Transcribiendo «{source.name}» y midiendo la voz")
    try:
        transcript, warnings = _transcribe(source, folder, profile, reporter)
        words = load_precise_words(transcript.outputs["words"])
        if progress:
            progress(f"Eligiendo tomas · Palabras detectadas ({len(words)})")
        spans, decisions = choose_takes(words, model)
        options = cut.build_parser().parse_args([str(source), "--salida", str(folder)])
        options.continues = continues
        # Without discarded takes a recorded score is already continuous. A single
        # source interval preserves its rhythm even across long gaps in speech.
        duration = probe_video(str(source))["duration"]
        keep_mix = not decisions and contains_music(source, duration, to_json_items(words))
        if keep_mix:
            options.requests = [TimeRequest(0.0, duration)]
            options.keep_pauses = True
            options.dejar_respiraciones = True
            options.bajar_fondo = 0
            options.quitar_ruido = NO_DENOISER
            reason = "Se conserva la toma completa con su música original, sin acortar pausas ni bajar el fondo."
            decisions.append({"start": 0.0, "end": duration, "reason": reason})
        else:
            options.requests = _requests(words, spans)
        paths = cut.resolve_paths(options)
        if progress:
            progress(reason if keep_mix else "Ajustando cortes en silencio y respetando pausas de acción")
        def review_pauses(plan, analysis):
            review_action_pauses(model, plan, analysis, progress, decisions)

        plan = cut.build_plan(paths, options, reporter, review_pauses=review_pauses)
        if progress:
            progress("Preparando la toma con su mezcla original" if keep_mix else
                     "Preparando una sola toma" if len(plan.placed) == 1 else
                     f"Uniendo {len(plan.placed)} tramos con fundidos")
        cut.render_plan(plan, paths, options, reporter, plain_progress=False)
    except UsageError as error:
        raise ValueError(f"No se pudo preparar «{source.name}». {error}") from error
    video = plan.written['video']
    if not continues:
        ending = check_ending(video, probe_video(video)['duration'], plan.written['words'])
        if ending.status == ERROR:
            raise RuntimeError(f"Falló la revisión del final de «{source.name}». {ending.detail}")
    if plan.natural:
        for pause in plan.pauses:
            kept = round(pause.result_duration * 1000)
            action = "Se acortó" if pause.shortened else "Se conservó"
            decisions.append({"start": pause.start, "end": pause.end,
                              "reason": f"{action} la pausa de {pause.duration * 1000:.0f} a {kept} ms. "
                                        + " ".join(pause.reasons + pause.confidence_reasons)})
    first = plan.placed[0]
    if first.start == 0 and first.lead is not None and first.lead < MIN_LEAD_BEFORE_VOICE_SECONDS:
        warnings.append("El archivo original comienza con la voz muy cerca del inicio. Se conservó desde "
                        "la primera muestra. Revisá si la grabación ya empezaba con una palabra incompleta.")
    for message in warnings + plan.warnings + plan.pause_warnings:
        decisions.append({"warning": True, "reason": message})
        if progress:
            progress(message)
    return {"video": video, "words": plan.written["words"], "cuts": plan.written["cuts"], "decisions": decisions}
