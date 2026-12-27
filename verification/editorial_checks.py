"""Check finished edits using the evidence emitted by each renderer."""
import json
import os
import sys

from reel_contracts import (EDITORIAL_SUFFIX, JOINED_EDITORIAL_KEY, JOINED_PATH_KEYS, JOINED_PIECES_KEY,
                            KIND_GRAPHIC, KIND_TEXT,
                            SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY, WORDS_SUFFIX, companion_path)
from editorial_lint.constants import MISSING_LAYER_RULE, MIN_LINT_SECONDS, OPENING_BEAT_SECONDS
from editorial_lint.direction import reel_preferences
from editorial_lint.context import parse_exceptions, project_fields
from kinetic_delivery import is_illustration
from results import CheckResult, ERROR, INFO, OK, WARNING
from sound_checks import load_sound_record
from thresholds import KIT_FOLDER

CHECK_NAME = "Capas"
LAYER_SUMMARY = "texto animado, cámara, gráficos animados y efectos de sonido"
SEVERITIES = {"error": ERROR, "warning": WARNING}


def has_editorial_report(video_path):
    return os.path.isfile(companion_path(video_path, EDITORIAL_SUFFIX))


def check_reel_energy(report, fields, *, duration=None, opening=True):
    """The EKIA report proves the opening cues and music presence but not the source track's pulse."""
    if report["height"] <= report["width"]:
        return []
    settings = reel_preferences(fields)
    results = []
    long_enough = (report["duration"] if duration is None else duration) >= MIN_LINT_SECONDS
    if opening and long_enough and settings.dynamic and not any(event["layer"] in {"camera", "graphic"}
                                    and 0 <= event["start"] <= OPENING_BEAT_SECONDS for event in report["events"]):
        results.append(CheckResult(CHECK_NAME, ERROR, "Apertura quieta. Mové la cámara o animá una idea en el primer segundo."))
    if report.get("audio", {}).get("has_music"):
        if settings.music == "off":
            results.append(CheckResult(CHECK_NAME, ERROR, "La pieza pide omitir la música añadida."))
        elif long_enough and settings.music == "energetic":
            results.append(CheckResult(CHECK_NAME, WARNING,
                                       "El informe no mide el pulso de la pista. Escuchá su arranque y la mezcla con la voz."))
    return results


def _review_report(video_path, transcription_path=None, *, delivery=None, duration=None, opening=True):
    """Reuse the kit checks against the current MP4 and preserve any findings from the render."""
    tools = os.path.join(KIT_FOLDER, "tools")
    if tools not in sys.path:
        sys.path.append(tools)
    path = companion_path(video_path, EDITORIAL_SUFFIX)
    try:
        from editorial.quality import REQUIRED, review
        with open(path, encoding="utf-8") as report_file:
            report = json.load(report_file)
        with open(transcription_path or companion_path(video_path, WORDS_SUFFIX), encoding="utf-8") as words_file:
            words = json.load(words_file)
        issues = report["issues"] + review(video_path, report, words)
        # A planned layer without actual ink, movement or sound still fails locally.
        layers = {event["layer"] for event in report["events"]}
        missing = {label for layer, label in REQUIRED.items() if layer not in layers}
        findings = dict.fromkeys((SEVERITIES[issue["severity"]], issue["message"]) for issue in issues
                                 if not (delivery and issue["code"] == "missing_layer"))
        results = [CheckResult(CHECK_NAME, status, message) for status, message in findings]
        results.extend(check_reel_energy(report, project_fields(delivery or video_path),
                                         duration=duration, opening=opening))
    except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError, ZeroDivisionError) as error:
        return [CheckResult(CHECK_NAME, ERROR, f"ERROR: no pude verificar «{path}» ({error}). POR QUÉ: falta "
                            "confirmar las capas del video. CÓMO: revisá la instalación de EKIA y conservá los "
                            "archivos .words.json y .editorial.json que genera tools/reel.py junto a la versión.")], set()
    return results, missing


def check_editorial_report(video_path, transcription_path=None):
    results, _ = _review_report(video_path, transcription_path)
    return results or [CheckResult(CHECK_NAME, OK, LAYER_SUMMARY)]


def _editorial_videos(manifest, cuts_path):
    """Walk nested joins relative to their own manifests, reviewing reused pieces only once."""
    from checks import load_cuts_manifest

    video_key, list_key = JOINED_PATH_KEYS
    active = set()
    visited = set()
    videos = {}

    def visit(path, current=None):
        identity = os.path.normcase(os.path.realpath(path))
        if identity in active:
            raise ValueError(f"ciclo entre listas de piezas en «{path}»")
        if identity in visited:
            return
        active.add(identity)
        if current is None:
            current = load_cuts_manifest(path)
        folder = os.path.dirname(path)
        for piece in current.get(JOINED_PIECES_KEY, []):
            if piece.get(JOINED_EDITORIAL_KEY):
                video = os.path.abspath(os.path.join(folder, piece[video_key]))
                videos[video] = None
            else:
                visit(os.path.abspath(os.path.join(folder, piece[list_key])))
        active.remove(identity)
        visited.add(identity)

    visit(cuts_path, manifest)
    return videos


def check_joined_editorial(manifest, cuts_path, duration):
    """Check each public render on its own timeline. Its first camera cue starts at the piece boundary."""
    findings = []
    missing_in_all = None
    try:
        videos = _editorial_videos(manifest, cuts_path)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        return [CheckResult(CHECK_NAME, ERROR, f"ERROR: no pude recorrer las piezas de «{cuts_path}» ({error}). "
                            "POR QUÉ: no se pueden verificar los informes originales. CÓMO: restaurá las listas "
                            "de cortes de las piezas y revisá sus rutas antes de volver a unir.")]
    for index, video in enumerate(videos):
        results, missing = _review_report(video, delivery=cuts_path, duration=duration, opening=index == 0)
        missing_in_all = missing if missing_in_all is None else missing_in_all & missing
        for result in results:
            findings.append(CheckResult(result.name, result.status, f"{os.path.basename(video)} · {result.detail}"))
    if missing_in_all:
        findings.append(CheckResult(CHECK_NAME, ERROR, f"ERROR: falta {', '.join(sorted(missing_in_all))} en la unión. "
                                    "POR QUÉ: la entrega completa necesita las cuatro capas. CÓMO: incorporá lo que "
                                    "falta en el plan de una pieza, renderizala de nuevo y volvé a unir."))
    if missing_in_all is not None and not findings:
        findings.append(CheckResult(CHECK_NAME, OK, LAYER_SUMMARY))
    return findings


def _has_motion(element, frame_count):
    """Compare ink bounds within the same element, never two unrelated words or two different drawings."""
    boxes = (box for frame, box in element.boxes.items() if 0 <= frame < frame_count)
    first = next(boxes, None)
    return any(box != first for box in boxes)


def missing_layer_reason(video_path):
    """Why the project leaves a layer out on purpose, or None if it does not say so."""
    return parse_exceptions(project_fields(video_path)).get(MISSING_LAYER_RULE)


def check_kinetic_layers(video_path, layout):
    animated = {element.kind for element in layout.elements
                if (element.kind == KIND_TEXT or is_illustration(element)) and _has_motion(element, layout.frame_count)}
    try:
        sound, _ = load_sound_record(video_path)
    except (OSError, ValueError) as error:
        return CheckResult(CHECK_NAME, ERROR, str(error))
    duration = layout.frame_count / layout.fps
    evidence = {
        "texto animado": KIND_TEXT in animated,
        "movimiento de cámara": layout.camera_motion,
        "gráfico animado": KIND_GRAPHIC in animated,
        "efecto de sonido": sound and any(0 <= float(effect[SOUND_EFFECT_TIME_KEY]) < duration
                                        for effect in sound.get(SOUND_EFFECTS_KEY, [])),
    }
    missing = [label for label, found in evidence.items() if not found]
    accepted = missing_layer_reason(video_path)
    if missing and accepted:
        return CheckResult(CHECK_NAME, INFO, f"sin {', '.join(missing)}, por la excepción de la pieza: {accepted}")
    if missing:
        reason = ("Un trazo de énfasis no reemplaza una ilustración animada." if "gráfico animado" in missing
                  else "La versión completa necesita las cuatro capas.")
        return CheckResult(CHECK_NAME, ERROR, f"ERROR: falta evidencia de {', '.join(missing)}. POR QUÉ: {reason} "
                           "CÓMO: revisá los gráficos y textos en .layout.json y los efectos en .sound.json. "
                           "Renderizá de nuevo y verificá la versión unida. Si la dejaste afuera a propósito, anotá el motivo en "
                           f"project.txt: «excepcion: {MISSING_LAYER_RULE} | <motivo>».")
    return CheckResult(CHECK_NAME, OK, LAYER_SUMMARY)
