"""Shared direction checks for the planned shots and the measurements of the export."""
from dataclasses import dataclass
from pathlib import Path
import json
import math
from reel_contracts import PROFILE_PATTERN, profile_file

from .constants import ANGLE_CUT_MIN_CHANGE, MIN_LINT_SECONDS, DIRECTION_GAP_SECONDS, MAX_STILL_SHARE
from .constants import (MIN_ATTACKS_PER_SECOND, OPENING_BEAT_SECONDS, OPENING_MOTION_MIN_POSITIONS,
                        OPENING_MOTION_MIN_TRAVEL, OPENING_MOTION_SAMPLE_COUNT)
from .model import ERROR, Finding

WORKSPACE = Path(__file__).resolve().parents[2]
RULE_ID = "kinetic.direction"


def _profile(fields):
    """Only an explicit profile can require its own style. A missing private profile grants no identity."""
    name = dict(fields).get("para", "").casefold()
    if not name or not PROFILE_PATTERN.fullmatch(name):
        return {}
    path = profile_file(WORKSPACE / "profiles", name, "director.json")
    if not path.exists():
        return {}
    profile = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(profile, dict) or type(profile.get("protect_kinetic", False)) is not bool:
        raise ValueError(f"Revisá protect_kinetic en {path.name}.")
    return profile


@dataclass(frozen=True)
class DirectedRest:
    """A local listening or viewing decision, in seconds of the final cut."""
    start: float
    end: float
    kind: str
    reason: str
    redundant_click: float | None = None

    def covers(self, start, end):
        return self.start <= start < self.end and end <= self.end


def directed_rests(fields):
    for key, value in fields:
        if key != "descanso":
            continue
        interval, _, description = value.partition("|")
        kind, _, rest = description.partition("|")
        reason, requested, cue = rest.partition("|")
        try:
            start, end = (float(number) for number in interval.split("-"))
            click = float(cue) if requested else None
        except ValueError as error:
            raise ValueError("En project.txt, usá descanso: inicio-fin | lectura o gesto | motivo.") from error
        if not (0 <= start < end and math.isfinite(end) and kind.strip() in {"gesto", "lectura"} and reason.strip()):
            raise ValueError("Revisá el intervalo, la intención y el motivo de descanso en project.txt.")
        if click is not None and not start <= click < end:
            raise ValueError("Indicá el segundo exacto del clic redundante dentro del descanso.")
        yield DirectedRest(start, end, kind.strip(), reason.strip(), click)


@dataclass(frozen=True)
class ReelPreferences:
    dynamic: bool
    music: str
    identity: str | None
    footage: bool = False
    recurring_presenter: bool = False
    approve_models: bool = False
    mixed_captions: bool = True
    studio_voice: bool = True
    rests: tuple = ()


def reel_preferences(fields):
    """Resolve each setting independently. Never borrow another client's brand."""
    project = dict(fields)
    return resolve_preferences(project, _profile(fields), tuple(directed_rests(fields)))


def resolve_preferences(project, profile, rests=()):
    personal = profile.get("reels", {})
    preferences = profile.get("preferences", {})
    allowed = {"rhythm", "music", "backdrop", "presenter", "approve_models", "mixed_captions", "studio_voice"}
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
    flags = {"approve_models": personal.get("approve_models", False),
             "mixed_captions": personal.get("mixed_captions", True),
             "studio_voice": personal.get("studio_voice", True)}
    for key, value in flags.items():
        if type(value) is not bool:
            raise ValueError(f"Usá true o false para reels.{key} en la ficha del cliente.")
    return ReelPreferences(rhythm == "dynamic", music, _identity(profile), backdrop == "footage",
                           presenter == "recurring", rests=rests, **flags)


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


def opening_frames(fps):
    """Sample the same opening beat in the plan and in the export."""
    last = max(0, math.ceil(OPENING_BEAT_SECONDS * fps) - 1)
    return sorted({round(index * last / (OPENING_MOTION_SAMPLE_COUNT - 1))
                   for index in range(OPENING_MOTION_SAMPLE_COUNT)})


def opening_motion(tracks):
    """Check displacement or scale per subject, excluding titles and incidental jitter."""
    for boxes in tracks:
        positions = {tuple(box) for box in boxes}
        if len(positions) < OPENING_MOTION_MIN_POSITIONS:
            continue
        if any(max(axis) - min(axis) >= OPENING_MOTION_MIN_TRAVEL for axis in zip(*positions)):
            return True
    return False


def opening_issue(duration, transitions, tracks=(), rests=()):
    if (duration >= MIN_LINT_SECONDS and not any(0 < moment <= OPENING_BEAT_SECONDS for moment in transitions)
            and not any(rest.covers(0, OPENING_BEAT_SECONDS) for rest in rests) and not opening_motion(tracks)):
        return "Apertura quieta. Mostrá una acción reconocible o un cambio de plano en el primer segundo."


def direction_issues(duration, still_seconds, face_seconds, directions, transitions, sounds, rests=()):
    """Use elapsed time, including both ends, so clustered cues cannot mask a long gap."""
    if duration < MIN_LINT_SECONDS:
        return
    if still_seconds > duration * MAX_STILL_SHARE:
        yield f"Imágenes fijas durante {still_seconds:.1f} de {duration:.1f} s. Animá la acción o recuperá la toma."
    if duration < DIRECTION_GAP_SECONDS:
        return
    if face_seconds >= MIN_LINT_SECONDS and not any(rest.covers(0, duration) for rest in rests):
        for missing in sorted({"acercamiento", "alejamiento"} - directions):
            yield f"Falta un {missing} visible. Revisá la cámara en los tramos a cuadro."
    for title, times in (("transición", transitions), ("efecto de sonido", sounds)):
        boundaries = [time for rest in rests for time in (rest.start, rest.end)]
        points = [0, *sorted(time for time in [*times, *boundaries] if 0 < time < duration), duration]
        for start, end in zip(points, points[1:]):
            if end - start >= DIRECTION_GAP_SECONDS and not any(rest.covers(start, end) for rest in rests):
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
