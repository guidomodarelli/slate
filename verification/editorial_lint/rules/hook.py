"""Opening: the first seconds have to hook the viewer."""
from reel_contracts import COMMENT_LABEL_PREFIX, SOUND_EFFECT_LEVEL_KEY, SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY, SOUND_LEVEL_SUBTLE

from ..constants import (HOOK_INTRO_IGNORED_SECONDS, HOOK_SECONDS, HOOK_TITLE_MIN_HEIGHT_PX, HOOK_TITLE_SECONDS,
                         MIN_LINT_SECONDS)
from ..measures import angle_cuts, first_time, illustrations_of, text_height, text_words
from ..model import WARNING, Finding, rule

HOOK_FIX = ("en los primeros 2 s poné un título grande (heavy, de color) y un movimiento: un objeto pixel que entre, un "
            "cambio de ángulo con zoom, un pixelado o un sonido medio/fuerte con peak_sound(…, level)")


def opening_events(context):
    """What happens in the first HOOK_SECONDS: a list of short texts."""
    events = []
    for illustration in illustrations_of(context.elements):
        if illustration.seconds(context.fps)[0] <= HOOK_SECONDS:
            events.append("una ilustración")
            break
    if any(time <= HOOK_SECONDS for time in context.pixelate_times or []):
        events.append("un pixelado")
    if any(HOOK_INTRO_IGNORED_SECONDS <= time <= HOOK_SECONDS for time in angle_cuts(context.elements, context.fps)):
        events.append("un cambio de ángulo")
    loud = [effect for effect in (context.sound or {}).get(SOUND_EFFECTS_KEY, [])
            if effect.get(SOUND_EFFECT_LEVEL_KEY) != SOUND_LEVEL_SUBTLE
            and float(effect[SOUND_EFFECT_TIME_KEY]) <= HOOK_SECONDS]
    if loud:
        events.append("un sonido medio o fuerte")
    return events


@rule("hook.weak-first-seconds", "los primeros 2 s sin título grande o sin movimiento", needs_layout=True)
def check_opening(context):
    if context.duration < MIN_LINT_SECONDS:
        return []
    opening_titles = [word for word in text_words(context.elements)
                      if first_time(word, context.fps) < HOOK_TITLE_SECONDS]
    # A reel that answers a comment opens with it: the hook title uses the same place and enters afterwards.
    has_comment = any(element.label.startswith(COMMENT_LABEL_PREFIX) and first_time(element, context.fps) < HOOK_TITLE_SECONDS
                      for element in context.elements)
    has_title = has_comment or any(text_height(word) >= HOOK_TITLE_MIN_HEIGHT_PX for word in opening_titles)
    events = opening_events(context)
    problems = []
    if not has_title:
        problems.append(f"no hay un texto de {HOOK_TITLE_MIN_HEIGHT_PX} px de alto o más en el primer segundo")
    if not events:
        problems.append(f"en los primeros {HOOK_SECONDS:g} s no entra ninguna ilustración, pixelado, cambio de ángulo "
                        "ni sonido medio o fuerte")
    if not problems:
        return []
    return [Finding("hook.weak-first-seconds", WARNING, "; ".join(problems) + " (no se mide si la persona está de perfil)",
                    HOOK_FIX, ((0.0, HOOK_SECONDS),))]
