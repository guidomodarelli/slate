"""Layout measurements shared by several rules: illustrations (with pixel scenes merged), angle changes and zoom
levels."""
import re
from dataclasses import dataclass
from statistics import median

from kinetic_delivery import is_illustration   # what counts as an illustration is defined by the kinetic delivery check
from reel_contracts import KIND_FACE, KIND_TEXT, SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY

from .constants import ACTOR_SUFFIX_PATTERN, ANGLE_CUT_MIN_CHANGE, FRAME_AREA_PX
from .model import CAMERA_LAYER, GRAPHICS_LAYER, SOUND_LAYER

ACTOR_SUFFIX = re.compile(ACTOR_SUFFIX_PATTERN)
ZOOM_LEVEL_TOLERANCE = 1 + ANGLE_CUT_MIN_CHANGE


@dataclass(frozen=True)
class Illustration:
    """An illustration, a pixel object or a scene (the actors of a pixel scene are grouped)."""
    name: str
    first_frame: int
    last_frame: int
    peak_width: int
    peak_height: int
    peak_area_share: float

    def seconds(self, fps):
        return self.first_frame / fps, (self.last_frame + 1) / fps

    @property
    def longest_side(self):
        return max(self.peak_width, self.peak_height)


def illustrations_of(elements):
    """The layout illustrations. The "...-actor-N" elements of a pixel scene form a single one, with the box that joins them."""
    groups = {}
    for element in elements:
        if not is_illustration(element):
            continue
        match = ACTOR_SUFFIX.match(element.id)
        groups.setdefault(match.group("scene") if match else element.id, []).append(element)
    found = []
    for name, members in groups.items():
        frames = sorted({frame for member in members for frame in member.boxes})
        peak = (0, 0, 0)
        for frame in frames:
            boxes = [member.boxes[frame] for member in members if frame in member.boxes]
            width = max(box[2] for box in boxes) - min(box[0] for box in boxes)
            height = max(box[3] for box in boxes) - min(box[1] for box in boxes)
            if width * height > peak[0] * peak[1]:
                peak = (width, height, frame)
        found.append(Illustration(name, frames[0], frames[-1], peak[0], peak[1], peak[0] * peak[1] / FRAME_AREA_PX))
    return sorted(found, key=lambda item: item.first_frame)


def face_widths(elements):
    """{frame: face box width}, or {} if the layout has no face."""
    for element in elements:
        if element.kind == KIND_FACE:
            return {frame: box[2] - box[0] for frame, box in element.boxes.items()
                    if frame not in element.secondary_face_frames}
    return {}


def angle_cuts(elements, fps):
    """Seconds of the angle changes: jumps in the face width between two consecutive frames."""
    widths = face_widths(elements)
    return [frame / fps for frame in sorted(widths)
            if frame - 1 in widths and abs(widths[frame] / widths[frame - 1] - 1) >= ANGLE_CUT_MIN_CHANGE]


def zoom_levels(elements, fps):
    """How many distinct zoom levels there are: the typical face width in each shot (between two angle changes),
    grouped with the angle-change tolerance. None if the layout has no face."""
    widths = face_widths(elements)
    if not widths:
        return None
    frames = sorted(widths)
    shots, current = [], [widths[frames[0]]]
    for previous, frame in zip(frames, frames[1:]):
        if frame - previous > 1 or abs(widths[frame] / widths[previous] - 1) >= ANGLE_CUT_MIN_CHANGE:
            shots.append(current)
            current = []
        current.append(widths[frame])
    shots.append(current)
    typical = sorted(median(shot) for shot in shots)
    levels, base = 0, None
    for width in typical:
        if base is None or width > base * ZOOM_LEVEL_TOLERANCE:
            levels, base = levels + 1, width
    return levels


def text_words(elements):
    """The layout text words, each one once: an on-top copy drawn in an unmasked scene is dropped only when its
    behind-the-person version is also in the layout; a word that only exists on top (a title over a pixel stage or an
    insert) is kept."""
    present = {element.id for element in elements}
    return [element for element in elements
            if element.kind == KIND_TEXT and not (element.unmasked_of and element.unmasked_of in present)]


def text_height(element):
    return max(box[3] - box[1] for box in element.boxes.values())


def first_time(element, fps):
    return min(element.boxes) / fps


# "text-0002-03" and "text-0002-behind-03" are words of block 2. The "-text-01" of a card numbers its blocks, not words.
TEXT_BLOCK_PATTERN = re.compile(r"^(?P<block>text-\d+)(?:-behind)?-\d+$")


def effect_times(sound, duration):
    """The sorted times of the effects that play inside the video: the engine also records the ones past its end."""
    return sorted(float(effect[SOUND_EFFECT_TIME_KEY]) for effect in sound.get(SOUND_EFFECTS_KEY, [])
                  if SOUND_EFFECT_TIME_KEY in effect and 0 <= float(effect[SOUND_EFFECT_TIME_KEY]) < duration)


def absent_layers(context):
    """The layers the piece does not have at all. One that is there, even if poor, is still judged by its rules."""
    present = {CAMERA_LAYER: context.camera_moves, GRAPHICS_LAYER: bool(illustrations_of(context.elements)),
               SOUND_LAYER: context.sound is None or bool(effect_times(context.sound, context.duration))}
    return {layer for layer, found in present.items() if not found}


def _joined_box(boxes):
    return (min(box[0] for box in boxes), min(box[1] for box in boxes),
            max(box[2] for box in boxes), max(box[3] for box in boxes))


def _same_text(first, second):
    """Do two blocks read as one text? Yes if the gap between them is smaller than their letters: from one line to the
    next or, at the same height, from side to side."""
    letters = min(first[4], second[4])
    vertical_gap = max(first[1], second[1]) - min(first[3], second[3])
    horizontal_gap = max(first[0], second[0]) - min(first[2], second[2])
    return horizontal_gap <= letters if vertical_gap < 0 else vertical_gap <= letters


def _separate_texts(blocks):
    """Is there more than one text to read? A block can join the text through another one: the lines of a title."""
    text, pending = blocks[:1], blocks[1:]
    while pending:
        joined = [block for block in pending if any(_same_text(block, member) for member in text)]
        if not joined:
            return True
        text = text + joined
        pending = [block for block in pending if block not in joined]
    return False


def competing_texts(elements, fps, minimum_seconds):
    """The (from, to) stretches of at least `minimum_seconds` with two separate texts on screen."""
    frames = {}
    for word in text_words(elements):
        match = TEXT_BLOCK_PATTERN.match(word.id)
        block = match.group("block") if match else word.id
        for frame, box in word.boxes.items():
            frames.setdefault(frame, {}).setdefault(block, []).append(box)
    busy = [frame for frame, blocks in sorted(frames.items())
            if _separate_texts([(*_joined_box(boxes), max(box[3] - box[1] for box in boxes)) for boxes in blocks.values()])]
    runs = []
    for frame in busy:
        if runs and frame == runs[-1][1] + 1:
            runs[-1][1] = frame
        else:
            runs.append([frame, frame])
    return [(first / fps, (last + 1) / fps) for first, last in runs if (last + 1 - first) / fps >= minimum_seconds]
