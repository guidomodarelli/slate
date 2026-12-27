"""Reads what the rules measure: layout, sound, video and the project exceptions."""
import json
import os
from itertools import chain
from pathlib import Path

from layout_checks import layout_path_for, load_layout
from reel_contracts import (KIND_FACE, WORK_SUFFIX, SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY, has_kinetic_record,
                            project_files, selected_transcript)
from sound_checks import load_sound_record

from .constants import (EXCEPTION_KEY, EXCEPTION_SEPARATOR, KINETIC_STYLE, MOTION_GRAPHICS_STYLES,
                        STUDIO_DURATION_TOLERANCE_SECONDS, STUDIO_MOVIE, STYLE_KEY)
from .direction import reel_preferences
from .model import LintContext
from .rules.story import review_reel
from .breath_measure import measure_kept_breaths
from .continuity_measure import measure_continuity
from .video_measure import measure_motion, measure_recurring_background, measure_rests, video_timing


class LintInputError(Exception):
    """A file the linter needs to measure is missing or broken."""


def project_records(reel_path):
    """Read each applicable record once, nearest first, preserving repeated exception lines."""
    for path in project_files(os.path.dirname(os.path.abspath(reel_path))):
        with open(path, encoding="utf-8-sig") as project_file:
            fields = [(key.strip().casefold(), value.strip()) for key, _, value in
                      (line.partition(":") for line in project_file) if value.strip()]
        yield path, fields


def version_destination(reel_path):
    """Resolve an isolated director attempt to its owning version before reading private resources."""
    destination = Path(reel_path).absolute()
    stage = destination.parent
    work = stage.parent.parent
    # The director stages each attempt two levels below <output>.work.
    if (stage.name.startswith("attempt-") and stage.parent.name.startswith("render-")
            and work.name == destination.with_suffix(WORK_SUFFIX).name):
        return work.parent / destination.name
    return destination


def project_fields(reel_path):
    """Local review notes replace exceptions without erasing the project's identity."""
    fields = []
    original = Path(reel_path).absolute()
    destination = version_destination(original)
    stage = original.parent
    records = project_records(original)
    if destination != original:
        records = chain(records, project_records(destination))
    inherited = {"para", STYLE_KEY, "ritmo", "musica", "fondo", "presentador"}
    for index, (_, record) in enumerate(records):
        current, parent = dict(fields).get("para"), dict(record).get("para")
        if current and parent and current.casefold() != parent.casefold():
            break
        missing = inherited - dict(fields).keys()
        fields.extend((key, value) for key, value in record if index == 0 or key in missing)
        if inherited <= dict(fields).keys():
            break
    session = destination.with_suffix(WORK_SUFFIX) / "session.json"
    if session.is_file() and not session.is_symlink():
        draft = json.loads(session.read_text(encoding="utf-8-sig"))
        if isinstance(draft, dict) and draft.get("profile") == dict(fields).get("para"):
            # A resumed draft can replace --no-music. The active job and published
            # director report reflect finish, while session.json describes the draft.
            rendering = destination != original
            record = stage / "job.json" if rendering else destination.with_suffix(".director.json")
            selected = draft.get("music")
            if record.is_file() and not record.is_symlink():
                music = json.loads(record.read_text(encoding="utf-8-sig")).get("music")
                track = music.get("path") if isinstance(music, dict) else music
                selected = track and (selected or draft.get("no_music") is True)
            if selected:
                fields.append(("_selected_music", True))
            elif draft.get("no_music") is True:
                fields.append(("musica", "off"))
    return fields


def parse_exceptions(fields):
    """{rule id: reason} from the "excepcion: <id> | <reason>" lines. Without a reason it does not count: it is ignored."""
    exceptions = {}
    for key, value in fields:
        if key != EXCEPTION_KEY:
            continue
        rule_id, _, reason = value.partition(EXCEPTION_SEPARATOR)
        if rule_id.strip() and reason.strip():
            exceptions[rule_id.strip()] = reason.strip()
    return exceptions


def is_kinetic_project(reel_path, fields):
    """Recognize kinetic reels by the project style or the engine's reports."""
    return ((STYLE_KEY, KINETIC_STYLE) in [(key, value.casefold()) for key, value in fields]
            or has_kinetic_record(reel_path))


def is_motion_graphics_project(fields):
    """Does the project.txt name a style without a person on camera?"""
    return any(key == STYLE_KEY and value.casefold() in MOTION_GRAPHICS_STYLES for key, value in fields)


def studio_sound(reel_path, duration):
    """The sounds of a 3D piece, in the shape of a .sound.json, or None if its project is missing, broken or from another
    version of the reel."""
    path = os.path.join(os.path.dirname(os.path.abspath(reel_path)), *STUDIO_MOVIE)
    try:
        with open(path, encoding="utf-8") as movie_file:
            movie = json.load(movie_file)
        if abs(float(movie["duration"]) - duration) > STUDIO_DURATION_TOLERANCE_SECONDS:
            return None
        return {SOUND_EFFECTS_KEY: [{SOUND_EFFECT_TIME_KEY: float(sound["time"])} for sound in movie["sounds"]]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _load_reel_layout(reel_path, fields):
    """The layout, or None for a 3D piece (its engine writes none). LintInputError if it is missing or broken."""
    layout_path = layout_path_for(reel_path)
    if not os.path.isfile(layout_path):
        if is_motion_graphics_project(fields):
            return None
        raise LintInputError(f"falta «{os.path.basename(layout_path)}»: el linter mide el layout que escribe el motor "
                             "kinético, así que no puede juzgar el reel")
    try:
        return load_layout(layout_path)
    except ValueError as error:
        raise LintInputError(f"no pude leer el layout: {error}") from error


def load_context(reel_path, measure_video=True):
    """The reel's LintContext. LintInputError if what it measures is missing or broken."""
    fields = project_fields(reel_path)
    layout = _load_reel_layout(reel_path, fields)
    if layout is not None:
        duration, fps, size, elements = layout.frame_count / layout.fps, layout.fps, layout.size, layout.elements
    else:
        timing = video_timing(reel_path)
        if timing is None:
            raise LintInputError(f"ffprobe no pudo leer la duración de «{os.path.basename(reel_path)}»")
        (duration, fps, size), elements = timing, ()
    motion_graphics = is_motion_graphics_project(fields) or not any(element.kind == KIND_FACE for element in elements)
    try:
        sound, _ = load_sound_record(reel_path)
    except (OSError, ValueError) as error:
        raise LintInputError(str(error)) from error
    if sound is None and motion_graphics:
        sound = studio_sound(reel_path, duration)
    try:
        preferences = reel_preferences(fields) if layout and not layout.silent_text else None
        protected = bool(preferences and preferences.identity)
    except (ValueError, OSError) as error:
        raise LintInputError(f"No pude validar el perfil de Kinetic. {error}") from error
    dynamic = bool(preferences and preferences.dynamic)
    pixelates, stretched, holds = (measure_motion(reel_path, fps, layout.blender, elements if dynamic else (), size)
                                   if measure_video and layout is not None else (None, (), None))
    return LintContext(duration, fps, size, elements, sound, pixelates,
                       parse_exceptions(fields), measure_kept_breaths(reel_path) if measure_video else None,
                       measure_continuity(reel_path, duration, fps) if measure_video else None,
                       review_reel(reel_path, duration), motion_graphics, layout is not None,
                       measure_rests(reel_path, dynamic=dynamic) if measure_video and motion_graphics else None,
                       layout is None or layout.camera_motion, protected, bool(layout and layout.hyperframes),
                       layout.transitions if layout else (), preferences,
                       measure_recurring_background(reel_path, elements, fps) if measure_video and protected else (),
                       stretched_edges=stretched, graphic_holds=holds,
                       transcript_path=selected_transcript(reel_path) if layout and not layout.silent_text else None)
