"""Rhythm: the face with subtitles must not stay alone for too long."""
from ..constants import BARE_STRETCH_ERROR_SECONDS, BARE_STRETCH_WARN_SECONDS
from ..measures import illustrations_of
from ..model import GRAPHICS_LAYER, ERROR, INFO, WARNING, Finding, rule, span_text

BARE_STRETCH_FIX = ("sumá una ilustración (PixelProp, PixelPropSequence, un ícono de auto_inserts), una escena a pantalla "
                    "completa (PixelStageScene) o un pixelado (Pixelate) en cada idea nueva del relato, o dividí el "
                    "tramo con un cambio de ángulo y un objeto de lo que se dice")


def bare_stretches(context):
    """The (from, to) stretches without any illustration, scene or pixelate."""
    covered = sorted(illustration.seconds(context.fps) for illustration in illustrations_of(context.elements))
    covered += [(time, time) for time in context.pixelate_times or []]
    if context.reel_preferences:
        covered.extend((rest.start, min(rest.end, context.duration)) for rest in context.reel_preferences.rests
                       if rest.start < context.duration)
    covered.sort()
    stretches, cursor = [], 0.0
    for start, end in covered:
        if start > cursor:
            stretches.append((cursor, start))
        cursor = max(cursor, end)
    if context.duration > cursor:
        stretches.append((cursor, context.duration))
    return stretches


@rule("rhythm.bare-stretch", "tramo largo con solo la cara y los subtítulos", needs_layout=True, layer=GRAPHICS_LAYER)
def check_bare_stretch(context):
    stretches = bare_stretches(context)
    longest = max((end - start for start, end in stretches), default=0.0)
    if longest < BARE_STRETCH_WARN_SECONDS:
        return []
    severity = ERROR if longest >= BARE_STRETCH_ERROR_SECONDS else WARNING
    long_ones = [stretch for stretch in stretches if stretch[1] - stretch[0] >= BARE_STRETCH_WARN_SECONDS]
    return [Finding("rhythm.bare-stretch", severity,
                    f"hay {longest:.1f} s seguidos con solo la cara y los subtítulos, sin ilustración, escena ni "
                    f"pixelado (límite: aviso desde {BARE_STRETCH_WARN_SECONDS:g} s, error desde "
                    f"{BARE_STRETCH_ERROR_SECONDS:g} s): {span_text(long_ones)}", BARE_STRETCH_FIX, tuple(long_ones))]


@rule("rhythm.phrase-continuity", "continuidad de voz a voz en cada unión")
def check_continuity(context):
    rule_id = "rhythm.phrase-continuity"
    if context.continuity is None:
        return [Finding(rule_id, INFO, "No se pudo medir la continuidad con audio sin mezclar.",
                        "Verificá el corte, el crudo y su lista de cortes, y ejecutá el control con video.")]
    return [Finding(rule_id, WARNING if cut is not None else INFO, message,
                    "Revisá la unión en el corte sin música y conservá las pausas intencionales.",
                    ((cut, cut),) if cut is not None else ())
            for cut, message in context.continuity]
