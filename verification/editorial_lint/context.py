"""Lee lo que miden las reglas: layout, sonido, video y las excepciones del proyecto."""
import os

from layout_checks import layout_path_for, load_layout
from reel_contracts import SOUND_SUFFIX, companion_path
from sound_checks import load_sound_record

from .constants import (EXCEPTION_KEY, EXCEPTION_SEPARATOR, KINETIC_STYLE, PROJECT_FILES, PROJECT_SEARCH_LEVELS,
                        STYLE_KEY)
from .model import LintContext
from .video_measure import measure_pixelates


class LintInputError(Exception):
    """Falta o está roto un archivo que el linter necesita para medir."""


def project_fields(reel_path):
    """Las líneas «clave: valor» del project.txt de la carpeta del reel o de las de arriba (a lo sumo
    PROJECT_SEARCH_LEVELS), o [] si no hay."""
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
    """{id de regla: motivo} de las líneas «excepcion: <id> | <motivo>». Sin motivo no vale: se ignora."""
    exceptions = {}
    for key, value in fields:
        if key != EXCEPTION_KEY:
            continue
        rule_id, _, reason = value.partition(EXCEPTION_SEPARATOR)
        if rule_id.strip() and reason.strip():
            exceptions[rule_id.strip()] = reason.strip()
    return exceptions


def is_kinetic_project(reel_path, fields):
    """¿Es un reel del motor kinético? Lo dice el project.txt o el registro de sonido que deja el motor."""
    return ((STYLE_KEY, KINETIC_STYLE) in [(key, value.casefold()) for key, value in fields]
            or os.path.isfile(companion_path(reel_path, SOUND_SUFFIX)))


def load_context(reel_path, measure_video=True):
    """El LintContext del reel. LintInputError si falta o está roto el layout."""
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
    return LintContext(duration, layout.fps, layout.size, layout.elements, sound, pixelates,
                       parse_exceptions(project_fields(reel_path)))
