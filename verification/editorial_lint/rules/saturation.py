"""Saturation: a motion graphics piece needs rests, one text at a time and few sounds. Only for pieces without a person
on camera, where the image never rests on a face."""
import math

from ..constants import DYNAMIC_REST_MIN_SECONDS, MAX_SECONDS_WITHOUT_REST, REST_MIN_SECONDS, SECONDS_PER_SOUND, TWO_TEXTS_MIN_SECONDS
from ..measures import competing_texts, effect_times
from ..model import INFO, MOTION_GRAPHICS, WARNING, Finding, rule, span_text


@rule("rhythm.no-rest", "la imagen no descansa después de las ideas", scope=MOTION_GRAPHICS)
def check_rests(context):
    if context.rests is None:
        return [Finding("rhythm.no-rest", INFO, "no se midió el movimiento: no se leyó el video",
                        "corré el linter sin --no-video y verificá que el MP4 abra con ffmpeg")]
    minimum = DYNAMIC_REST_MIN_SECONDS if context.reel_preferences and context.reel_preferences.dynamic else REST_MIN_SECONDS
    edges = [0.0, *(edge for rest in context.rests for edge in rest), context.duration]
    restless = [(start, end) for start, end in zip(edges[::2], edges[1::2]) if end - start > MAX_SECONDS_WITHOUT_REST]
    if not restless:
        return []
    return [Finding("rhythm.no-rest", WARNING,
                    f"la imagen pasa más de {MAX_SECONDS_WITHOUT_REST:g} s sin bajar la intensidad durante {minimum:g} s: "
                    f"{span_text(restless)}",
                    "Dejá leer la idea con un movimiento suave y sin sumar otro foco de atención.", tuple(restless))]


@rule("text.two-at-once", "dos textos distintos para leer a la vez", scope=MOTION_GRAPHICS)
def check_competing_texts(context):
    if not context.has_layout:
        return [Finding("text.two-at-once", INFO, "el motor 3D no anota los textos: no pude medir si hay dos a la vez",
                        "miralo en la hoja a tamaño celu: donde haya un texto en pantalla, sacá los subtítulos")]
    spans = competing_texts(context.elements, context.fps, TWO_TEXTS_MIN_SECONDS)
    if not spans:
        return []
    return [Finding("text.two-at-once", WARNING, f"hay dos textos distintos para leer a la vez: {span_text(spans)}",
                    "dejá uno: el texto grande nombra la idea y, mientras está, no van subtítulos", tuple(spans))]


@rule("sound.too-many", "demasiados efectos de sonido para la duración", scope=MOTION_GRAPHICS)
def check_sound_count(context):
    if context.sound is None:
        return [Finding("sound.too-many", INFO, "no encontré la lista de sonidos de esta versión: no pude contarlos",
                        "dejá al lado del MP4 su .sound.json o la carpeta studio con el movie.json de esta versión")]
    count, allowed = len(effect_times(context.sound, context.duration)), math.ceil(context.duration / SECONDS_PER_SOUND)
    if count <= allowed:
        return []
    return [Finding("sound.too-many", WARNING,
                    f"hay {count} efectos en {context.duration:.0f} s y el tope es {allowed} (uno cada "
                    f"{SECONDS_PER_SOUND:g} s en promedio)",
                    "dejá solo los que marcan un cambio que se ve y sacá los que acompañan cada pieza que cae")]
