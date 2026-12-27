"""Require evidence of viewing and visible depth without inventing a creative score or audience data."""
from editorial_lint.constants import MIN_LINT_SECONDS
from blender_library import check_shots
from editorial_lint.context import project_fields
from editorial_lint.direction import reel_preferences
from layout_checks import visibility_runs
from script_lint.evidence import explained

QUESTIONS = ("clarity", "curiosity", "surprise", "recall", "identification", "desire", "originality", "action")
FIRST_VIEW = ((0, "frame"), (1, "one"), (3, "three"))
ENERGY_LEVELS = (1, 2, 3)
VIEWING_PASSES = {"silent": "sin sonido", "sound": "con sonido"}


def _inside(second, duration):
    return type(second) in (int, float) and 0 <= second < duration


def _coverage(entries, duration):
    """Combine independent reviews without adding overlapping time twice or diluting a gap."""
    intervals = {mode: [] for mode in VIEWING_PASSES}
    if not isinstance(entries, list):
        raise ValueError("faltan los tramos que revisó cada persona")
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("by"), str) or not entry["by"].strip():
            raise ValueError("identificá a quien revisó cada tramo")
        mode, start, stop = entry.get("pass"), entry.get("at"), entry.get("until")
        if not isinstance(mode, str) or mode not in intervals or not _inside(start, duration) or not (
                type(stop) in (int, float) and start < stop <= duration):
            raise ValueError("tramo de revisión inválido. Indicá silent o sound y los segundos de inicio y fin")
        intervals[mode].append((start, stop))
    for mode, spans in intervals.items():
        through = 0
        for start, stop in [*sorted(spans), (duration, duration)]:
            if start > through:
                raise ValueError(f"falta revisar {VIEWING_PASSES[mode]} entre {through:.2f} y {start:.2f} s")
            through = max(through, stop)


def _evidence(notes, keys, seen, context):
    if not isinstance(notes, dict):
        raise ValueError(f"falta {context}")
    for field in keys:
        sentence = notes.get(field)
        if not explained(sentence):
            raise ValueError(f"{context}, falta explicar {field}")
        identity = " ".join(sentence.casefold().split())
        if identity in seen:
            raise ValueError(f"{context}, la evidencia de {field} está repetida")
        seen.add(identity)


def _timed(note, duration, seen, label):
    if (not isinstance(note, dict) or set(note) != {"at", "evidence"}
            or not _inside(note["at"], duration)):
        raise ValueError(f"{label}, registrá segundo y evidencia sin puntaje")
    _evidence(note, ("evidence",), seen, label)


def _arc(stages, duration, seen):
    """Levels are relative to the piece. A quiet explanation also has a focus and a release."""
    if duration < MIN_LINT_SECONDS:
        return
    if not isinstance(stages, list) or len(stages) < 3:
        raise ValueError("faltan los cambios de energía de la apertura, desarrollo y cierre")
    previous = -1
    levels = []
    for stage in stages:
        _evidence(stage, ("picture", "sound"), seen, "curva audiovisual")
        second, level = stage.get("at"), stage.get("energy")
        if (not _inside(second, duration) or second <= previous
                or type(level) is not int or level not in ENERGY_LEVELS):
            raise ValueError("curva audiovisual, ordená los segundos y elegí energía 1, 2 o 3")
        levels.append(level)
        previous = second
    directions = {second > first for first, second in zip(levels, levels[1:]) if second != first}
    if stages[0]["at"] > 3 or previous < duration * 2 / 3 or len(directions) != 2:
        raise ValueError("curva audiovisual, ubicá una subida y una bajada desde el arranque hasta el último tercio")


def _depth(report, video, duration, layout, seen):
    """Derive the required shots from actual rendered frames, even across separately joined pieces."""
    tracks = dict(layout.blender) if layout is not None else {}
    fields = project_fields(video)
    shots = check_shots(video, fields, tracks, approval_required=reel_preferences(fields).approve_models)
    intervals = [(name, start, end) for name, frames in tracks.items() for start, end in visibility_runs(frames)]
    reviews = report.get("depth", [])
    if not isinstance(reviews, list) or len(reviews) != len(intervals):
        spans = ", ".join(f"{name} {start/layout.fps:.2f}–{end/layout.fps:.2f} s" for name, start, end in intervals)
        raise ValueError(f"revisá la profundidad de cada plano de Blender ({spans or 'sin planos registrados'})")
    for entry in reviews:
        _evidence(entry, ("shape", "reflection", "shadow"), seen, "volumen de Blender")
        start, end = entry.get("at"), entry.get("until")
        if not (_inside(start, duration) and _inside(end, duration) and start <= end):
            raise ValueError("Blender, elegí dos instantes en orden dentro del plano")
        first, last = round(start * layout.fps), round(end * layout.fps)
        match = next((interval for interval in intervals if interval[0] == entry.get("shot")
                      and interval[1] <= first <= last <= interval[2]), None)
        if match is None or (match[1] < match[2] and first == last):
            raise ValueError(f"Blender, entre {start} y {end} s no hay dos vistas del mismo plano sin revisar")
        intervals.remove(match)
    performances = report.get("robot", [])
    appearances = sorted(run for name, frames in tracks.items() if shots.has_robot(name)
                         for run in visibility_runs(frames))
    if not isinstance(performances, list) or len(performances) != len(appearances):
        raise ValueError(f"revisá la intención, gesto y reacción de las {len(appearances)} apariciones del robot")
    for note, (first, last) in zip(performances, appearances):
        _evidence(note, ("intent", "gesture", "result"), seen, "personalidad del robot")
        if not _inside(note.get("at"), duration) or not first <= round(note["at"] * layout.fps) <= last:
            raise ValueError("ubicá cada gesto en la aparición correspondiente del robot")


def check_creative_review(report, video, duration, layout, seen):
    """Keep technical deductions independent from an audience-first editorial assessment."""
    _coverage(report.get("coverage"), duration)
    first = report.get("first_view")
    _evidence(first, [key for second, key in FIRST_VIEW if second < duration] + ["question"], seen,
              "primera mirada sin notas")
    _timed(first.get("exit"), duration, seen, "primer riesgo de abandono")
    creative = report.get("creative")
    if not isinstance(creative, dict) or set(creative) != set(QUESTIONS):
        raise ValueError(f"faltan las ocho respuestas creativas ({', '.join(QUESTIONS)})")
    for key in QUESTIONS:
        _timed(creative[key], duration, seen, key)
    _arc(report.get("arc"), duration, seen)
    _depth(report, video, duration, layout, seen)
    _evidence(report.get("learning"), ("rule", "verifier", "reviewer"), seen, "mejora de la edición")
