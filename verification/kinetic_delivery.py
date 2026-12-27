"""Check the final export against the kinetic style requirements."""
import hashlib
from pathlib import Path

from reel_contracts import (ACCENT_LABEL, COMMENT_LABEL_PREFIX, KINETIC_SOUND_GAP_SECONDS, KIND_GRAPHIC, SCENE_LINK, SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY,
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
    effects = (load_sound_record(video)[0] or {}).get(SOUND_EFFECTS_KEY, [])
    duration = layout.frame_count / layout.fps
    peaks = [float(effect[SOUND_EFFECT_TIME_KEY]) for effect in effects
             if 0 <= float(effect[SOUND_EFFECT_TIME_KEY]) < duration]
    cuts = cut_times_in_video(manifest) if manifest else []
    still_on_purpose = layers_optional and not layout.camera_motion
    if cuts and not still_on_purpose and not any(0 < time < duration for time in layout.transitions):
        results.append(_error("El montaje tiene cortes pero no registra transiciones. Dirigí un cambio de ángulo "
                              "con zoom o un pixelado donde acompañe el relato."))
    if not peaks and not layers_optional:
        results.append(_error("Falta un efecto audible dentro del reel. Elegí un gesto importante para acompañar."))
    ordered = sorted(peaks)
    for index, first in enumerate(ordered):
        for following in range(index + 1, len(ordered)):
            second = ordered[following]
            if round(second - first, 8) >= KINETIC_SOUND_GAP_SECONDS:
                break
            results.append(CheckResult("Dirección kinética", WARNING,
                                       f"Efectos muy juntos en {first:.2f} y {second:.2f} s. "
                                       "Revisá si alcanza con el acento principal."))
    return results
