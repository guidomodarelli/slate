"""Gráficos: que haya ilustraciones, que se lean en el celu y que alguna sea una escena grande."""
from ..constants import (BIG_SCENE_ERROR_MIN_SECONDS, BIG_SCENE_MIN_AREA_SHARE, BIG_SCENE_WARN_MIN_SECONDS,
                         MIN_ILLUSTRATION_SIDE_PX, SMALL_ILLUSTRATION_ERROR_SHARE)
from ..measures import illustrations_of
from ..model import ERROR, WARNING, Finding, rule, span_text


@rule("graphics.no-illustrations", "ninguna ilustración: solo trazos de énfasis")
def check_no_illustrations(context):
    if illustrations_of(context.elements):
        return []
    return [Finding("graphics.no-illustrations", ERROR,
                    "el reel no tiene ninguna ilustración ni escena: los únicos gráficos son trazos de énfasis (o no hay)",
                    "agregá objetos de lo que se dice con PixelProp o PixelPropSequence (styles/kinetic/prop_overlays.py), "
                    "íconos con auto_inserts.py o una PixelStageScene; el trazo de énfasis no cuenta como imagen")]


@rule("graphics.too-small", "ilustraciones demasiado chicas para el celu")
def check_small_illustrations(context):
    illustrations = illustrations_of(context.elements)
    small = [item for item in illustrations if item.longest_side < MIN_ILLUSTRATION_SIDE_PX]
    if not small:
        return []
    share = len(small) / len(illustrations)
    severity = ERROR if share >= SMALL_ILLUSTRATION_ERROR_SHARE else WARNING
    spans = [item.seconds(context.fps) for item in small]
    biggest = max(item.longest_side for item in small)
    return [Finding("graphics.too-small", severity,
                    f"{len(small)} de {len(illustrations)} ilustraciones miden menos de {MIN_ILLUSTRATION_SIDE_PX} px de "
                    f"lado mayor (la más grande de ellas, {biggest} px; a tamaño celu, un tercio): {span_text(spans)}",
                    f"agrandalas a {MIN_ILLUSTRATION_SIDE_PX} px o más: PixelProp(…, pixel_size=…) más grande, o una "
                    "PixelStageScene; los íconos de auto_inserts.py están topados por ICON_SIDE (210 px): para más "
                    "grande usá PixelProp o subí esa constante. Sin tapar la cara (el motor las corre a los costados)", tuple(spans))]


@rule("graphics.no-full-screen-scene", "ninguna escena grande a pantalla completa")
def check_big_scene(context):
    if context.duration < BIG_SCENE_WARN_MIN_SECONDS:
        return []
    illustrations = illustrations_of(context.elements)
    if any(item.peak_area_share >= BIG_SCENE_MIN_AREA_SHARE for item in illustrations):
        return []
    biggest = max((item.peak_area_share for item in illustrations), default=0.0)
    severity = ERROR if context.duration >= BIG_SCENE_ERROR_MIN_SECONDS else WARNING
    return [Finding("graphics.no-full-screen-scene", severity,
                    f"ningún gráfico ocupa al menos el {BIG_SCENE_MIN_AREA_SHARE:.0%} del cuadro (el mayor ocupa el "
                    f"{biggest:.1%}): el reel de {context.duration:.0f} s no tiene una escena que rompa con la cara",
                    "armá una escena para la idea más importante con PixelStageScene (styles/kinetic/pixel_stage.py: "
                    "StageActor con objetos que entran, se mueven y se transforman) o con una InsertScene (styles/kinetic/auto_inserts.py) a pantalla completa, en el momento "
                    "de la frase clave")]
