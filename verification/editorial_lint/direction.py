"""Shared direction checks for the planned shots and the measurements of the export."""
from pathlib import Path
import json
import re

from .constants import ANGLE_CUT_MIN_CHANGE, MIN_LINT_SECONDS, DIRECTION_GAP_SECONDS, MAX_STILL_SHARE
from .model import ERROR, Finding

WORKSPACE = Path(__file__).resolve().parents[2]
RULE_ID = "kinetic.direction"


def protected_identity(fields):
    """Only an explicit profile can require its own style. A missing private profile grants no identity."""
    name = dict(fields).get("para", "").casefold()
    if not name or not re.fullmatch(r"[\w-]+", name):
        return None
    path = WORKSPACE / "profiles" / f"{name}.director.json"
    if path.resolve() != path:
        raise ValueError(f"Revisá el enlace del perfil {name}.")
    if not path.exists():
        return None
    profile = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(profile, dict) or type(profile.get("protect_kinetic", False)) is not bool:
        raise ValueError(f"Revisá protect_kinetic en {path.name}.")
    if not profile.get("protect_kinetic"):
        return None
    preferences = profile.get("preferences")
    if not isinstance(preferences, dict) or preferences.get("identity") != "pixel":
        raise ValueError(f"Revisá preferences.identity en {path.name}. Se esperaba pixel.")
    return preferences["identity"]


def zoom_directions(widths):
    """Track both extrema so a gradual move can reverse beyond the first threshold crossing."""
    directions = set()
    narrowest, widest = float("inf"), 0
    for width in widths:
        if width <= 0:
            continue
        if width / narrowest >= 1 + ANGLE_CUT_MIN_CHANGE:
            directions.add("acercamiento")
        if widest / width >= 1 + ANGLE_CUT_MIN_CHANGE:
            directions.add("alejamiento")
        narrowest, widest = min(narrowest, width), max(widest, width)
    return directions


def direction_issues(duration, still_seconds, face_seconds, directions, transitions, sounds):
    """Use elapsed time, including both ends, so clustered cues cannot mask a long gap."""
    if duration < MIN_LINT_SECONDS:
        return
    if still_seconds > duration * MAX_STILL_SHARE:
        yield f"Imágenes fijas durante {still_seconds:.1f} de {duration:.1f} s. Animá la acción o recuperá la toma."
    if duration < DIRECTION_GAP_SECONDS:
        return
    if face_seconds >= MIN_LINT_SECONDS:
        for missing in sorted({"acercamiento", "alejamiento"} - directions):
            yield f"Falta un {missing} visible. Revisá la cámara en los tramos a cuadro."
    for title, times in (("transición", transitions), ("efecto de sonido", sounds)):
        points = [0, *sorted(time for time in times if 0 < time < duration), duration]
        for start, end in zip(points, points[1:]):
            if end - start >= DIRECTION_GAP_SECONDS:
                yield f"De {start:.2f} a {end:.2f} s sin {title}. Marcá un cambio de idea dentro de ese tramo."


def finding(message):
    return Finding(RULE_ID, ERROR, message, "Recuperá la dirección de Kinetic y verificá el nuevo montaje.")
