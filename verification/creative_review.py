"""Require evidence of viewing and visible depth without inventing a creative score or audience data."""
from editorial_lint.constants import MIN_LINT_SECONDS
from blender_library import check_shots
from editorial_lint.context import project_fields
from editorial_lint.direction import reel_preferences
from kinetic_delivery import is_illustration
from layout_checks import visibility_runs
from reel_contracts import KIND_FACE
from script_lint.evidence import explained
from spoken_exchanges import TIME_PRECISION, spoken_exchanges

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


def _viewing_question(layout):
    """Suggest the scale of the story only if the image record identifies the format."""
    if layout is None:
        return ""
    presenter = any(item.kind == KIND_FACE and item.boxes for item in layout.elements)
    if presenter:
        if layout.blender or any(is_illustration(item) and item.boxes for item in layout.elements):
            return "Con presentador, ¿qué cambia en cada intervención y cómo se devuelve el foco?"
        return ""
    if layout.blender and layout.frame_count:
        frames = {frame for track in layout.blender.values() for frame in track}
        if len(frames) == layout.frame_count and min(frames) == 0 and max(frames) == layout.frame_count - 1:
            return "En la animación completa, ¿qué une la primera acción con el desenlace?"
    return ""


def _decision(note, report, seen, label, *, exchange=False):
    """One concrete alternative, defended or linked to the one deduction for that choice."""
    keys = {"at", "mode"} if exchange else {"at"}
    if "criterion" in note:
        criterion = note["criterion"]
        if (not isinstance(criterion, str) or criterion not in report["criteria"]
                or set(note) != keys | {"criterion"} or exchange and note["mode"] != "gap"):
            raise ValueError(f"{label}, usá el criterio afectado para una carencia comprobada")
        findings = report["criteria"][criterion]["deductions"]
        if not any(item["at"] == note["at"] for item in findings):
            raise ValueError(f"{label}, falta el hallazgo con problema, efecto y alternativa en {criterion}")
        return
    fields = {"alternative", "keep"}
    if exchange:
        fields.add("evidence")
    if set(note) != keys | fields or exchange and note["mode"] != "narrated":
        raise ValueError(f"{label}, compará otra puesta y justificá la elegida o vinculá un hallazgo")
    _evidence(note, sorted(fields), seen, label)


def _check_exchanges(notes, words, report, duration, seen):
    """A mechanical action or a generic voice note cannot close a spoken exchange by itself."""
    if not isinstance(notes, list):
        raise ValueError("exchanges requiere una lista de decisiones")
    cues = {cue.at: cue for cue in spoken_exchanges(words)}
    advice = []
    for note in notes:
        if not isinstance(note, dict) or not _inside(note.get("at"), duration):
            raise ValueError("ubicá cada intercambio en el segundo del verbo")
        second = note["at"]
        cue = cues.pop(round(second, TIME_PRECISION), None)
        if cue is None:
            raise ValueError(f"intercambio repetido o ajeno a la transcripción en {second:.2f} s")
        label = f"intercambio «{cue.phrase}» en {second:.2f} s"
        if note.get("mode") == "shown":
            initiative = note.get("initiates_at", second)
            response = note.get("responds_at")
            if (set(note) - {"initiates_at"} != {"at", "mode", "initiative", "response", "responds_at", "distinction"}
                    or not _inside(initiative, duration) or not _inside(response, duration) or response < initiative):
                raise ValueError(f"{label}, ubicá la iniciativa y la respuesta en orden dentro del video")
            _evidence(note, ("initiative", "response", "distinction"), seen, label)
        else:
            _decision(note, report, seen, label, exchange=True)
            if note["mode"] == "gap":
                advice.append(f"Falta resolver el {label}.")
    if cues:
        phrases = ", ".join(f"{cue.at:.2f} s «{cue.phrase}»" for cue in cues.values())
        raise ValueError(f"intercambios pendientes en visual_story.exchanges ({phrases}). "
                         "Contrastá iniciativa y respuesta, defendé la narración o señalá la acción que falta")
    return advice


def _visual_story(story, duration):
    """A cue for editorial judgement. Speech and lettering are legitimate parts of the story."""
    if not isinstance(story, dict) or not story or story.keys() - {"moments", "opportunities", "exchanges"}:
        raise ValueError("revisá las observaciones de relato visual en moments o exchanges")
    interactions = []
    advice = []
    for key in ("moments", "opportunities"):
        notes = story.get(key, [])
        if not isinstance(notes, list):
            raise ValueError(f"relato visual, {key} requiere una lista de observaciones")
        for note in notes:
            if not isinstance(note, dict) or not _inside(note.get("at"), duration):
                raise ValueError("ubicá la observación visual dentro de la pieza")
            second = note["at"]
            label = f"relato visual en {second:.2f} s"
            if key == "opportunities":
                _evidence(note, ("problem", "fix"), set(), label)
                advice.append(f"{second:.2f} s. {note['problem']} {note['fix']}")
                continue
            if "action" in note or "result" in note:
                _evidence(note, ("action", "result"), set(), label)
                interactions.append((note.get("shot"), second))
            if "support" in note or "action" not in note:
                _evidence(note, ("support",), set(), label)
    if advice:
        raise ValueError("decidí si conservar la puesta o descontar el problema antes de puntuar. " + " ".join(advice))
    return interactions


def _depth(report, video, duration, layout, seen):
    """Derive the required shots from actual rendered frames, even across separately joined pieces."""
    tracks = dict(layout.blender) if layout is not None else {}
    fields = project_fields(video)
    shots = check_shots(video, fields, tracks, approval_required=reel_preferences(fields).approve_models)
    intervals = [(name, start, end) for name, frames in tracks.items() for start, end in visibility_runs(frames)]
    interactions = _visual_story(report["visual_story"], duration) if "visual_story" in report else []
    missing = []
    for description, start, end in intervals:
        name = description.partition("|")[0].strip()
        if name in shots.demonstrations and not any(
                shot == name and start / layout.fps <= second < (end + 1) / layout.fps
                for shot, second in interactions):
            missing.append(f"«{name}» entre {start/layout.fps:.2f} y {(end+1)/layout.fps:.2f} s "
                           f"({shots.demonstrations[name]})")
    if missing:
        raise ValueError("ubicá la acción y su resultado por plano en visual_story.moments con shot. "
                         + ", ".join(missing))
    reviews = report.get("depth", [])
    if not isinstance(reviews, list) or len(reviews) != len(intervals):
        spans = ", ".join(f"{name} {start/layout.fps:.2f}–{end/layout.fps:.2f} s" for name, start, end in intervals)
        raise ValueError(f"revisá la profundidad de cada plano de Blender ({spans or 'sin planos registrados'})")
    for entry in reviews:
        _evidence(entry, ("shape", "material", "shadow", "movement", "pause"), seen, "plano de Blender")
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


def check_creative_review(report, video, duration, layout, seen, words):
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
    story = report.get("visual_story", {})
    if not isinstance(story, dict):
        raise ValueError("revisá las observaciones de relato visual")
    advice = _check_exchanges(story.get("exchanges", []), words, report, duration, seen)
    _depth(report, video, duration, layout, seen)
    challenge = report.get("challenge")
    if not isinstance(challenge, dict) or not _inside(challenge.get("at"), duration):
        raise ValueError("elegí en challenge un plano discutible y compará una alternativa en el mismo tiempo")
    _decision(challenge, report, seen, "la puesta en discusión")
    _evidence(report.get("learning"), ("rule", "verifier", "reviewer"), seen, "mejora de la edición")
    return _viewing_question(layout), advice
