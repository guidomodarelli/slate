"""Reads what the rules measure: layout, sound, video and the project exceptions."""
import os

from layout_checks import layout_path_for, load_layout
from reel_contracts import SOUND_SUFFIX, companion_path
from sound_checks import load_sound_record

from .constants import (EXCEPTION_KEY, EXCEPTION_SEPARATOR, KINETIC_STYLE, PROJECT_FILES, PROJECT_SEARCH_LEVELS,
                        STYLE_KEY)
from .model import LintContext
from .rules.story import review_reel
from .breath_measure import measure_kept_breaths
from .continuity_measure import measure_continuity
from .video_measure import measure_pixelates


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


def load_context(reel_path, measure_video=True):
    """The reel's LintContext. LintInputError if the layout is missing or broken."""
    layout_path = layout_path_for(reel_path)
    if not os.path.isfile(layout_path):
        raise LintInputError(f"falta «{os.path.basename(layout_path)}»: el linter mide el layout que escribe el motor "
                             "kinético, así que no puede juzgar el reel")
    try:
        layout = load_layout(layout_path)
    except ValueError as error:
        raise LintInputError(f"no pude leer el layout: {error}") from error
    sound, _ = load_sound_record(reel_path)
    duration = layout.frame_count / layout.fps
    pixelates = measure_pixelates(reel_path, layout.fps) if measure_video else None
    breaths = measure_kept_breaths(reel_path) if measure_video else None
    return LintContext(duration, layout.fps, layout.size, layout.elements, sound, pixelates,
                       parse_exceptions(project_fields(reel_path)), breaths,
                       measure_continuity(reel_path, duration, layout.fps) if measure_video else None,
                       review_reel(reel_path, duration))
