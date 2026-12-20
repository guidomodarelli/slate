"""Read-only timing advice on the cut before any soundtrack or graphics are rendered."""
from join_silences import silence_after_voice, silence_before_voice
from reel_contracts import KINETIC_SOUND_GAP_SECONDS
from thresholds import ANALYSIS_SAMPLE_RATE, JOIN_SILENCE_SEARCH_SECONDS
from voice_analysis import analyze, anchored_speech, load_mono, voice_windows

JOIN_WARNING_MS = 120


def _join_warnings(path, cuts):
    if not cuts:
        return
    samples = load_mono(path)
    duration = len(samples) / ANALYSIS_SAMPLE_RATE
    analysis = analyze(samples)
    speech = anchored_speech(analysis, voice_windows(analysis))
    if not speech.any():
        yield "No se detectó voz para medir las pausas. Revisá las uniones antes de entregar."
        return
    for cut in cuts:
        if not 0 < cut < duration:
            continue
        before = silence_after_voice(speech, cut)
        after = silence_before_voice(speech, cut)
        milliseconds = round(1000 * (min(before, cut) + min(after, duration - cut)))
        if milliseconds > JOIN_WARNING_MS:
            limited = max(before, after) >= JOIN_SILENCE_SEARCH_SECONDS
            yield (f"Unión en {cut:.3f} s: {'al menos ' if limited else ''}{milliseconds} ms de silencio. "
                   "Conservá la pausa si es intencional. Si no, revisá el corte antes de entregar.")


def warn_before_mix(path, cuts, events):
    """Warn about adjacent hits even if the cut is missing or its audio cannot be decoded."""
    ordered = sorted(events, key=lambda event: event.time)
    for first, second in zip(ordered, ordered[1:]):
        gap = round(second.time - first.time, 8)
        if gap < KINETIC_SOUND_GAP_SECONDS:
            print(f"  · aviso: {first.kind} en {first.time:.3f} s y {second.kind} en {second.time:.3f} s "
                  f"están a {gap:.3f} s. Separalos al menos {KINETIC_SOUND_GAP_SECONDS:g} s o elegí uno.", flush=True)
    try:
        for warning in _join_warnings(path, cuts):
            print(f"  · aviso: {warning}", flush=True)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"  · aviso: no pude medir el silencio en las uniones de «{path}». Revisá el audio. {error}", flush=True)
