"""Transitions: the pixelate measured in the video."""
from ..constants import PIXELATE_MIN_REEL_SECONDS
from ..model import CAMERA_LAYER, INFO, WARNING, ON_CAMERA, Finding, rule


@rule("transitions.no-pixelate", "ningún pixelado en los cortes", scope=ON_CAMERA, layer=CAMERA_LAYER)
def check_pixelate(context):
    if context.duration < PIXELATE_MIN_REEL_SECONDS:
        return []
    if context.pixelate_times is None:
        return [Finding("transitions.no-pixelate", INFO, "no se midieron los pixelados: no se leyó el video (con --no-video no se miden, o el MP4 no abre con ffmpeg)",
                        "corré el linter sin --no-video y verificá que el MP4 abra con ffmpeg")]
    if context.pixelate_times:
        return []
    return [Finding("transitions.no-pixelate", WARNING,
                    "el video no tiene ningún pixelado en los cortes (se midió la imagen cuadro por cuadro)",
                    "pedilo en el plan con ReelPlan(…, pixelates=[Pixelate(segundo_del_corte)]) (styles/kinetic/effects.py) "
                    "en las uniones entre piezas o en un cambio de idea; no en todos los cortes")]
