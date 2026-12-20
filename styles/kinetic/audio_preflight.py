"""Read-only timing advice on the cut before any soundtrack or graphics are rendered."""
from phrase_continuity import join_warnings
from reel_contracts import KINETIC_SOUND_GAP_SECONDS


def warn_before_mix(path, cuts, events):
    """Warn about adjacent hits even if the cut is missing or its audio cannot be decoded."""
    ordered = sorted(events, key=lambda event: event.time)
    for first, second in zip(ordered, ordered[1:]):
        gap = round(second.time - first.time, 8)
        if gap < KINETIC_SOUND_GAP_SECONDS:
            print(f"  · aviso: {first.kind} en {first.time:.3f} s y {second.kind} en {second.time:.3f} s "
                  f"están a {gap:.3f} s. Separalos al menos {KINETIC_SOUND_GAP_SECONDS:g} s o elegí uno.", flush=True)
    try:
        for _, warning in join_warnings(path, cuts):
            print(f"  · aviso: {warning}", flush=True)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"  · aviso: no pude medir el silencio en las uniones de «{path}». Revisá el audio. {error}", flush=True)
