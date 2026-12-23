"""Reads what the rules measure: layout, sound, video and the project exceptions."""
import json
import os

from layout_checks import layout_path_for, load_layout
from reel_contracts import (KIND_FACE, SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY, SOUND_SUFFIX,
                            companion_path)
from sound_checks import load_sound_record

from .constants import (EXCEPTION_KEY, EXCEPTION_SEPARATOR, KINETIC_STYLE, MOTION_GRAPHICS_STYLES, PROJECT_FILES,
                        PROJECT_SEARCH_LEVELS, STUDIO_DURATION_TOLERANCE_SECONDS, STUDIO_MOVIE, STYLE_KEY)
from .model import LintContext
from .rules.story import review_reel
from .breath_measure import measure_kept_breaths
from .continuity_measure import measure_continuity
from .video_measure import measure_pixelates, measure_rests, video_timing


class LintInputError(Exception):
    """A file the linter needs to measure is missing or broken."""


def project_fields(reel_path):
    """The "key: value" lines of the project.txt in the reel folder or the ones above it (at most
    PROJECT_SEARCH_LEVELS), or [] if there is none."""
    folder = os.path.dirname(os.path.abspath(reel_path))
    for _ in range(PROJECT_SEARCH_LEVELS):
        for name in PROJECT_FILES:
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                with open(path, encoding="utf-8-sig") as project_file:
                    return [(key.strip().casefold(), value.strip()) for key, _, value in
                            (line.partition(":") for line in project_file.read().splitlines()) if value.strip()]
        folder = os.path.dirname(folder)
    return []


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
    """Is it a kinetic-engine reel? The project.txt or the sound record the engine leaves says so."""
    return ((STYLE_KEY, KINETIC_STYLE) in [(key, value.casefold()) for key, value in fields]
            or os.path.isfile(companion_path(reel_path, SOUND_SUFFIX)))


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
    sound, _ = load_sound_record(reel_path)
    if sound is None and motion_graphics:
        sound = studio_sound(reel_path, duration)
    return LintContext(duration, fps, size, elements, sound,
                       measure_pixelates(reel_path, fps) if measure_video and layout is not None else None,
                       parse_exceptions(fields), measure_kept_breaths(reel_path) if measure_video else None,
                       measure_continuity(reel_path, duration, fps) if measure_video else None,
                       review_reel(reel_path, duration), motion_graphics, layout is not None,
                       measure_rests(reel_path) if measure_video and motion_graphics else None,
                       layout is None or layout.camera_motion is not False)
