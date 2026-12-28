"""Look for observable action. Punctuation effects and sound alone cannot carry the hook."""
from kinetic_delivery import is_illustration
from layout_checks import text_words
from reel_contracts import COMMENT_LABEL_PREFIX, KIND_FACE

from thresholds import HOOK_SECONDS

from ..constants import (HOOK_INTRO_IGNORED_SECONDS, HOOK_TITLE_MIN_HEIGHT_PX, HOOK_TITLE_SECONDS,
                         MIN_LINT_SECONDS)
from ..direction import opening_motion
from ..measures import angle_cuts, first_time, illustrations_of, text_height
from ..model import WARNING, Finding, rule

HOOK_FIX = ("Aislá el primer cuadro y los dos segundos siguientes sin audio ni explicaciones. Mostrá una acción, "
            "un contraste o una reacción que anticipe el resultado y contrastala con la primera frase.")


@rule("hook.weak-first-seconds", "foco o acción del gancho visual por revisar", needs_layout=True)
def check_opening(context):
    if context.duration < MIN_LINT_SECONDS:
        return []
    early_text = any(first_time(word, context.fps) < HOOK_TITLE_SECONDS and text_height(word) >= HOOK_TITLE_MIN_HEIGHT_PX
                     for word in text_words(context.elements))
    has_comment = any(element.label.startswith(COMMENT_LABEL_PREFIX) and first_time(element, context.fps) < HOOK_TITLE_SECONDS
                      for element in context.elements)
    arrivals = [item.first_frame / context.fps for item in illustrations_of(context.elements)]
    subjects = ([box for frame, box in element.boxes.items() if frame / context.fps < HOOK_SECONDS]
                for element in context.elements if (element.kind == KIND_FACE or is_illustration(element))
                and not element.letters)
    movement = opening_motion(subjects)
    early_subject = any(time < HOOK_TITLE_SECONDS for time in arrivals)
    event = (movement or any(0 < time < HOOK_SECONDS for time in arrivals)
             or any(HOOK_INTRO_IGNORED_SECONDS <= time < HOOK_SECONDS
                    for time in angle_cuts(context.elements, context.fps)))
    problems = []
    if not (early_subject or movement or early_text or has_comment):
        problems.append("no se identificó un foco inicial claro")
    if not event:
        problems.append("no se detectó una acción visual en los primeros dos segundos")
    if not problems:
        return []
    return [Finding("hook.weak-first-seconds", WARNING, ". ".join(problems) + ". Revisá también el gesto real.",
                    HOOK_FIX, ((0.0, HOOK_SECONDS),))]
