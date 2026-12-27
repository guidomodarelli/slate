"""Read-only timing advice on the cut before any soundtrack or graphics are rendered."""
from phrase_continuity import join_warnings
from kinetic_audio import timing_warnings


def warn_before_mix(path, cuts, events):
    """Warn about adjacent hits even if the cut is missing or its audio cannot be decoded."""
    for warning in timing_warnings(events):
        print(f"  · aviso: {warning}", flush=True)
    try:
        for _, warning in join_warnings(path, cuts):
            print(f"  · aviso: {warning}", flush=True)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"  · aviso: no pude medir el silencio en las uniones de «{path}». Revisá el audio. {error}", flush=True)
