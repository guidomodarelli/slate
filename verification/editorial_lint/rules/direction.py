"""Recheck the actual export rather than trusting the original job."""
from reel_contracts import KIND_GRAPHIC, STILL_INSERT_LABEL, SOUND_MUSIC_KEY, SOUND_MUSIC_PULSE
from ..constants import MIN_LINT_SECONDS
from ..direction import RULE_ID, direction_issues, finding, opening_frames, opening_issue, pulse_issue, zoom_directions
from ..measures import effect_times, face_widths
from ..model import rule


@rule(RULE_ID, "dirección cinética del perfil", needs_layout=True)
def check_direction(context):
    preferences = context.reel_preferences
    if preferences and preferences.dynamic:
        frames = opening_frames(context.fps)
        tracks = ([element.boxes[frame] for frame in frames if frame in element.boxes]
                  for element in context.elements if element.kind == KIND_GRAPHIC and not element.letters)
        issue = opening_issue(context.duration, context.transitions, tracks, preferences.rests)
        if issue:
            yield finding(issue)
    for track in (context.sound or {}).get(SOUND_MUSIC_KEY) or []:
        if not preferences or preferences.music == "calm" or (context.duration < MIN_LINT_SECONDS and preferences.music != "off"):
            continue
        issue = ("La pieza pide omitir la música añadida." if preferences.music == "off"
                 else pulse_issue(track.get(SOUND_MUSIC_PULSE)))
        if issue:
            yield finding(issue)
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
                                    directions, context.transitions, sounds, preferences.rests if preferences else ()):
        yield finding(message)
