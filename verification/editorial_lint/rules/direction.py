"""Recheck the actual export rather than trusting the original job."""
from reel_contracts import STILL_INSERT_LABEL
from ..direction import RULE_ID, direction_issues, finding, zoom_directions
from ..measures import effect_times, face_widths
from ..model import rule


@rule(RULE_ID, "dirección cinética del perfil", needs_layout=True)
def check_direction(context):
    if not context.protected:
        return
    if not context.hyperframes:
        yield finding("Falta evidencia de entradas animadas con HyperFrames en esta versión.")
    widths = face_widths(context.elements)
    stills = {frame for element in context.elements if element.label == STILL_INSERT_LABEL
              for frame in element.boxes}
    directions = zoom_directions(widths[frame] for frame in sorted(widths))
    sounds = effect_times(context.sound or {}, context.duration)
    for message in direction_issues(context.duration, len(stills) / context.fps, len(widths) / context.fps,
                                    directions, context.transitions, sounds):
        yield finding(message)
