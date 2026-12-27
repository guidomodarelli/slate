"""Shared direction checks for the planned shots and the measurements of the export."""
from dataclasses import dataclass
from pathlib import Path
import json
import math
import re

from .constants import ANGLE_CUT_MIN_CHANGE, MIN_LINT_SECONDS, DIRECTION_GAP_SECONDS, MAX_STILL_SHARE
from .constants import MIN_ATTACKS_PER_SECOND, OPENING_BEAT_SECONDS
from .model import ERROR, Finding

WORKSPACE = Path(__file__).resolve().parents[2]
RULE_ID = "kinetic.direction"


def _profile(fields):
    """Only an explicit profile can require its own style. A missing private profile grants no identity."""
    name = dict(fields).get("para", "").casefold()
    if not name or not re.fullmatch(r"[\w-]+", name):
        return {}
    path = WORKSPACE / "profiles" / f"{name}.director.json"
    if path.resolve() != path:
        raise ValueError(f"Revisá el enlace del perfil {name}.")
    if not path.exists():
        return {}
    profile = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(profile, dict) or type(profile.get("protect_kinetic", False)) is not bool:
        raise ValueError(f"Revisá protect_kinetic en {path.name}.")
    return profile


@dataclass(frozen=True)
class ReelPreferences:
    dynamic: bool
    music: str
    identity: str | None
    footage: bool = False
    recurring_presenter: bool = False
    approve_models: bool = False


def reel_preferences(fields):
    """Resolve each setting independently. Never borrow another client's brand."""
    project = dict(fields)
    return resolve_preferences(project, _profile(fields))


def resolve_preferences(project, profile):
    personal = profile.get("reels", {})
    preferences = profile.get("preferences", {})
    allowed = {"rhythm", "music", "backdrop", "presenter", "approve_models"}
    if not isinstance(personal, dict) or set(personal) - allowed or not isinstance(preferences, dict):
        raise ValueError("Revisá reels.rhythm y reels.music en el perfil de edición.")
    rhythm = project.get("ritmo", personal.get("rhythm", "dynamic"))
    music = "off" if preferences.get("music") == "off" else personal.get("music", "energetic")
    if project.get("_selected_music") is True and music == "off":
        music = "energetic"
    music = project.get("musica", music)
    if rhythm not in ("dynamic", "calm") or music not in ("energetic", "calm", "off"):
        raise ValueError("Usá dynamic o calm para el ritmo y energetic, calm u off para la música.")
    backdrop = project.get("fondo", personal.get("backdrop", "style"))
    if backdrop not in ("style", "footage"):
        raise ValueError("Usá style o footage para el fondo.")
    presenter = project.get("presentador", personal.get("presenter", "auto"))
    if presenter not in ("recurring", "auto"):
        raise ValueError("Usá recurring o auto para el presentador.")
    approve_models = personal.get("approve_models", False)
    if type(approve_models) is not bool:
        raise ValueError("Usá true o false para reels.approve_models en la ficha del cliente.")
    return ReelPreferences(rhythm == "dynamic", music, _identity(profile), backdrop == "footage",
                           presenter == "recurring", approve_models)


def _identity(profile):
    if not profile.get("protect_kinetic"):
        return None
    preferences = profile.get("preferences")
    if not isinstance(preferences, dict) or preferences.get("identity") != "pixel":
        raise ValueError("Revisá preferences.identity del perfil protegido. Se esperaba pixel.")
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


def opening_issue(duration, transitions):
    if duration >= MIN_LINT_SECONDS and not any(0 < moment <= OPENING_BEAT_SECONDS for moment in transitions):
        return "Apertura quieta. Marcá la primera frase con un cambio de plano o una transición en el primer segundo."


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



def pulse_issue(pulse):
    """A transient density screen, not a genre classifier or a tempo estimate."""
    if not isinstance(pulse, dict) or not all(type(pulse.get(key)) in (float, int)
                                              and math.isfinite(pulse[key]) and pulse[key] >= 0
                                              for key in ("first", "rate")):
        return "Falta medir el pulso de la música. Regenerá la mezcla desde la pista seleccionada."
    if pulse["first"] > OPENING_BEAT_SECONDS or pulse["rate"] < MIN_ATTACKS_PER_SECOND:
        return (f'Música con poco impulso al inicio ({pulse["rate"]:.2f} ataques/s, primero a {pulse["first"]:.2f} s). '
                "Elegí una pista rítmica que entre de inmediato y escuchala con la voz.")
