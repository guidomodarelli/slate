"""Read-only timing advice on the cut before any soundtrack or graphics are rendered."""
from pathlib import Path

from kinetic_audio import timing_warnings
from phrase_continuity import join_warnings
from reel_contracts import selected_transcript
from voice_analysis import closing_level_warning, energy_db, load_mono


def warn_before_mix(path, cuts, events, *, transcript_path=None):
    """Warn about adjacent hits even if the cut is missing or its audio cannot be decoded."""
    for warning in timing_warnings(events):
        print(f"  · aviso: {warning}", flush=True)
    transcript = Path(selected_transcript(path, transcript_path))
    if not cuts and not transcript.is_file():
        return
    try:
        samples = load_mono(path)
        for _, warning in join_warnings(path, cuts, samples=samples):
            print(f"  · aviso: {warning}", flush=True)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"  · aviso: no pude medir el audio de «{path}». Revisá el corte. {error}", flush=True)
        return
    if transcript.is_file():
        from checks import load_words
        try:
            warning = closing_level_warning(energy_db(samples), load_words(transcript))
        except (OSError, ValueError, TypeError, KeyError) as error:
            print(f"  · aviso: no pude comparar el cierre con «{transcript}». {error}", flush=True)
        else:
            if warning:
                print(f"  · aviso: {warning}", flush=True)
