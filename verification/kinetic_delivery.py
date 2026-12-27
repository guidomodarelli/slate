"""Check the final export against the kinetic style requirements."""
import hashlib
from pathlib import Path

from blender_library import UNSUPPORTED_ART, check_shots
from kinetic_audio import RecordedCue, timing_warnings
from reel_contracts import (ACCENT_LABEL, COMMENT_LABEL_PREFIX, KIND_GRAPHIC,
                            SCENE_LINK, SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY,
                            cut_times_in_video, find_project_file)
from results import CheckResult, ERROR, WARNING
from sound_checks import load_sound_record


def video_digest(path):
    """Identify the exact export even when two versions have the same duration."""
    digest = hashlib.sha256()
    with open(path, "rb") as video:
        for chunk in iter(lambda: video.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def project_requirements(video):
    """Read required scene identifiers and graphic labels from the project (the project.txt in the version folder or
    in the ones above it)."""
    path = find_project_file(Path(video).parent)
    if path is None:
        return False, []
    fields = [line.partition(":") for line in Path(path).read_text(encoding="utf-8-sig").splitlines()]
    values = [(key.strip().casefold(), value.strip().casefold()) for key, _, value in fields if value.strip()]
    return ("estilo", "kinetic") in values, [value for key, value in values if key == "recurso"]


def is_illustration(element):
    """Typographic accents and the answered comment have graphic bounds for placement checks only."""
    return (element.kind == KIND_GRAPHIC and not element.letters
            and not element.id.startswith("accent-") and element.label != ACCENT_LABEL
            and not element.label.startswith(COMMENT_LABEL_PREFIX))


def _error(detail):
    return CheckResult("Dirección kinética", ERROR, detail)


def _artwork_records(video, layout):
    """Do not accept a flat substitute just because another object was lit in Blender."""
    from editorial_lint.context import project_fields
    from editorial_lint.direction import reel_preferences
    from layout_checks import visibility_runs

    try:
        fields = project_fields(video)
        require_approval = reel_preferences(fields).approve_models
        selected = check_shots(video, fields, layout.blender, approval_required=require_approval)
    except (OSError, ValueError) as error:
        yield _error(f"Revisá los planos de Blender. {error}")
        return
    rendered = {}
    for shot, frames in layout.blender.items():
        name = shot.partition("|")[0].strip()
        runs = visibility_runs(frames)
        if len(runs) > 1:
            yield _error(f"Se repite el plano de Blender «{name}» en {runs[1][0] / layout.fps:.2f} s.")
        rendered[name] = set(frames)
    for element in layout.elements:
        if element.kind != KIND_GRAPHIC or not element.boxes:
            continue
        label = element.label.casefold()
        # A new model can legitimately keep its storyboard label. Require coverage by its own shot.
        if element.scene in rendered:
            missing = element.boxes.keys() - rendered[element.scene]
            if missing:
                yield _error(f"Falta el plano de Blender de «{element.label}» en {min(missing) / layout.fps:.2f} s.")
                continue
        elif label.startswith(UNSUPPORTED_ART) or label == "cronómetro":
            yield _error(f"Quedó una ilustración del plan «{element.label}» en "
                         f"{min(element.boxes) / layout.fps:.2f} s. Modelá la escena en Blender.")
            continue
        if require_approval:
            try:
                selected.check_label(element.scene, element.label)
            except ValueError as error:
                yield _error(f"{error} Revisá {min(element.boxes) / layout.fps:.2f} s.")


def check_requested_resources(layout, required):
    """An error for each illustration the project asks for that never shows up in the video."""
    visible = {value.casefold() for element in layout.elements if is_illustration(element)
               and any(0 <= frame < layout.frame_count for frame in element.boxes)
               for value in (element.label, element.scene, *(element.scene or '').split(SCENE_LINK)) if value}
    return [_error(f"Falta el recurso pedido «{resource}». Incorporalo a la escena y volvé a exportar.")
            for resource in required if resource not in visible]


def check_delivery(video, layout, manifest, required, layers_optional=False):
    """Compare the export with requested artwork, cuts and mix timestamps. With `layers_optional` (the project gives a
    reason for leaving a layer out) a piece without sound effects or without camera movement is accepted."""
    if layout is None:
        return [_error("Falta el registro kinético de cámara y gráficos. Renderizá el MP4 con su .layout.json.")]
    results = []
    if not layout.video_digest or layout.video_digest != video_digest(video):
        results.append(_error("El .layout.json no identifica este MP4. Integrá los cambios en el render y "
                              "regenerá los informes junto con el video final."))
    results += check_requested_resources(layout, required)
    results.extend(_artwork_records(video, layout))
    effects = (load_sound_record(video)[0] or {}).get(SOUND_EFFECTS_KEY, [])
    duration = layout.frame_count / layout.fps
    peaks = [RecordedCue.from_record(effect) for effect in effects
             if 0 <= float(effect[SOUND_EFFECT_TIME_KEY]) < duration]
    cuts = cut_times_in_video(manifest) if manifest else []
    still_on_purpose = layers_optional and not layout.camera_motion
    if cuts and not still_on_purpose and not any(0 < time < duration for time in layout.transitions):
        results.append(_error("El montaje tiene cortes pero no registra transiciones. Dirigí un cambio de ángulo "
                              "con zoom o un pixelado donde acompañe el relato."))
    if not peaks and not layers_optional:
        results.append(_error("Falta un efecto audible dentro del reel. Elegí un gesto importante para acompañar."))
    results.extend(CheckResult("Dirección kinética", WARNING, detail) for detail in timing_warnings(peaks))
    return results
