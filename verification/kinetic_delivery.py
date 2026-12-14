"""Check the final export against the kinetic style requirements."""
import hashlib
from pathlib import Path

from reel_contracts import (ACCENT_LABEL, EFFECT_WINDOW_SECONDS, KIND_GRAPHIC, SCENE_LINK, SOUND_EFFECT_LEVEL_KEY,
                            SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY,
                            SOUND_LEVEL_SUBTLE, cut_times_in_video)
from results import CheckResult, ERROR, WARNING
from sound_checks import load_sound_record

PROJECT_FILES = ("project.txt", "proyecto.txt")


def video_digest(path):
    """Identify the exact export even when two versions have the same duration."""
    digest = hashlib.sha256()
    with open(path, "rb") as video:
        for chunk in iter(lambda: video.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def project_requirements(video):
    """Read required scene identifiers and graphic labels from the project."""
    folder = Path(video).parent
    for name in PROJECT_FILES:
        path = folder / name
        if path.is_file():
            fields = [line.partition(":") for line in path.read_text(encoding="utf-8-sig").splitlines()]
            values = [(key.strip().casefold(), value.strip().casefold())
                      for key, _, value in fields if value.strip()]
            return ("estilo", "kinetic") in values, [value for key, value in values if key == "recurso"]
    return False, []


def is_illustration(element):
    """Typographic accents have graphic bounds for placement checks only."""
    return (element.kind == KIND_GRAPHIC and not element.letters
            and not element.id.startswith("accent-") and element.label != ACCENT_LABEL)


def _error(detail):
    return CheckResult("Dirección kinética", ERROR, detail)


def check_delivery(video, layout, manifest, required):
    """Compare the export with requested artwork, cuts and mix timestamps."""
    if not layout or layout.camera_motion is None:
        return [_error("Falta el registro kinético de cámara y gráficos. Renderizá el MP4 con su .layout.json.")]
    results = []
    if not layout.video_digest or layout.video_digest != video_digest(video):
        results.append(_error("El .layout.json no identifica este MP4. Integrá los cambios en el render y "
                              "regenerá los informes junto con el video final."))
    visible = {value.casefold() for element in layout.elements if is_illustration(element)
               and any(0 <= frame < layout.frame_count for frame in element.boxes)
               for value in (element.label, element.scene, *(element.scene or '').split(SCENE_LINK)) if value}
    for resource in required:
        if resource not in visible:
            results.append(_error(f"Falta el recurso pedido «{resource}». Incorporalo a la escena y volvé a exportar."))
    effects = (load_sound_record(video)[0] or {}).get(SOUND_EFFECTS_KEY, [])
    duration = layout.frame_count / layout.fps
    peaks = [float(effect[SOUND_EFFECT_TIME_KEY]) for effect in effects
             if 0 <= float(effect[SOUND_EFFECT_TIME_KEY]) < duration]
    cuts = cut_times_in_video(manifest) if manifest else []
    if cuts and not any(0 < time < duration for time in layout.transitions):
        results.append(_error("El montaje tiene cortes pero no registra transiciones. Dirigí un cambio de ángulo "
                              "con zoom o un pixelado donde acompañe el relato."))
    for cut in cuts:
        if not any(abs(peak - cut) <= EFFECT_WINDOW_SECONDS + 1 / layout.fps for peak in peaks):
            results.append(_error(f"Corte sin efecto sincronizado a los {cut:.2f} s. Alineá el pico con el corte."))
    if effects and all(effect.get(SOUND_EFFECT_LEVEL_KEY) == SOUND_LEVEL_SUBTLE for effect in effects):
        results.append(CheckResult("Dinámica", WARNING, "Todos los efectos son sutiles. Escuchá si los acentos "
                                   "se distinguen de los cortes de rutina sin tapar la voz."))
    return results
