"""Shared editorial references for the opt-in natural dialogue comparison."""
from pathlib import Path

from reel_contracts import CUTS_MANIFEST_SUFFIX, WORK_SUFFIX, project_files, version_destination
from thresholds import MAX_JOIN_SILENCE_SECONDS

NATURAL = "natural"
SENTENCE = (200, round(MAX_JOIN_SILENCE_SECONDS * 1000))
ENUMERATION = (120, 200)
REVEAL = (350, 600)
ENDING = (400, 600)
CLOSING_MARKS = "»”’'\"›)]}"


def natural_pacing(path):
    """Only the nearest explicit piece or project setting opts into the trial."""
    origin = Path(path).absolute()
    if origin.name.endswith(CUTS_MANIFEST_SUFFIX):
        origin = origin.with_name(origin.name.removesuffix(CUTS_MANIFEST_SUFFIX) + ".mp4")
    locations = [origin.parent, version_destination(origin).parent]
    # EKIA cuts each voice under vN/reel.work/clip-N before it renders the version.
    work = origin.parent.parent
    if origin.parent.name.startswith("clip-") and work.suffix == WORK_SUFFIX:
        locations.append(work.parent)
    for record in dict.fromkeys(record for folder in locations for record in project_files(folder)):
        for line in Path(record).read_text(encoding="utf-8-sig").splitlines():
            key, separator, value = line.partition(":")
            if separator and key.strip().casefold() == "pausas":
                mode = value.strip().casefold()
                if mode not in (NATURAL, "original"):
                    raise ValueError(f"Revisá «pausas» en {record}. Usá natural u original.")
                return mode == NATURAL
    return False


def unquoted(text):
    return text.strip().rstrip(CLOSING_MARKS).rstrip()


def reference(text):
    """An unpunctuated link has no lower bound. Never lengthen fluent speech."""
    token = unquoted(text)
    if token.endswith(("…", "...")):
        return REVEAL
    if token.endswith((".", "!", "?")):
        return SENTENCE
    if token.endswith((",", ";", ":")):
        return ENUMERATION
    return None


def target_seconds(text):
    interval = reference(text)
    return sum(interval) / 2000 if interval else None


def join_advice(text, cut, before, after):
    """Report warnings, not automatic trims. Keep both measured sides of the seam."""
    interval = reference(text)
    total = round((before + after) * 1000)
    if interval is None:
        if total <= SENTENCE[1]:
            return None
        reason = "sin puntuación concluyente, escuchá el enlace"
    elif interval[0] <= total <= interval[1]:
        return None
    else:
        reason = ("posible apuro" if total < interval[0] else "posible espera")
        reason += f", referencia de escucha {interval[0]}–{interval[1]} ms"
    return (f"Unión en {cut:.3f} s: {total} ms de voz a voz "
            f"({before * 1000:.0f} antes y {after * 1000:.0f} después), {reason}. "
            "Compará con el crudo y conservá la pausa si acompaña la intención.")
