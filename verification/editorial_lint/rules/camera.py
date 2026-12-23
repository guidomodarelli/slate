"""Camera: variety of zoom levels."""
from ..constants import MIN_LINT_SECONDS, MIN_ZOOM_LEVELS
from ..measures import zoom_levels
from ..model import CAMERA_LAYER, INFO, WARNING, ON_CAMERA, Finding, rule


@rule("camera.few-zoom-levels", "poca variedad de planos de zoom", scope=ON_CAMERA, needs_layout=True, layer=CAMERA_LAYER)
def check_zoom_levels(context):
    if context.duration < MIN_LINT_SECONDS:
        return []
    levels = zoom_levels(context.elements, context.fps)
    if levels is None:
        return [Finding("camera.few-zoom-levels", INFO, "el layout no trae la cara: no pude medir el zoom",
                        "renderizá con el motor kinético actual")]
    if levels >= MIN_ZOOM_LEVELS:
        return []
    return [Finding("camera.few-zoom-levels", WARNING,
                    f"la cámara usa {levels} plano(s) de zoom distinto(s) y se piden al menos {MIN_ZOOM_LEVELS}: "
                    "ancho y cerrado solos se vuelven predecibles",
                    "sumá un tercer encuadre en el FramingTimeline del plan (styles/kinetic/framing.py): un plano muy "
                    "cerrado en la palabra de énfasis, o un acercamiento lento dentro de una toma")]
