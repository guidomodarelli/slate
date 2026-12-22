"""«Día 8 de 22»: the day of a series, small and fixed for the whole piece.

It sits in the strip between the captions (auto_plan.CAPTION_BASE, plus their accent stroke) and the bottom of the safe
area, where nothing else is drawn: the title, the comment, the closing keyword and the split stage captions live at the
top. It goes on the left and only switches to the right, for the whole piece, if the face ever reaches the left corner.
In the layout it counts as lettering, never as an illustration.
"""
import kinetic_paths  # noqa: F401
from constants import WHITE
from layout_record import LetterLook, lettering, placed_ink_box
from motion import paste_rgba
from overlays import Overlay
from reel_contracts import WEIGHT_BOLD
from results import explained
from safe_layout import SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT
from typography import GROTESK, render_sprite

FIELD = "series_counter"
TEXT_SIZE = 44
BOTTOM_GAP = 4
SIDE_GAP = 6
SPACE_EM = 0.24


def _is_day(value):
    return type(value) is int and value >= 1


def read_series_counter(job):
    """The validated counter of a job, or None. Runs before any measurement of the video."""
    counter = job.get(FIELD)
    if counter is None:
        return None
    reason = "el número queda fijo toda la pieza y se publicaría un día equivocado"
    if not isinstance(counter, dict) or not {"day"} <= set(counter) <= {"day", "total"}:
        raise ValueError(explained(f"{FIELD} no trae el día de la serie", reason,
                                   f'escribí {FIELD} como {{"day": 8, "total": 22}} (total es opcional)'))
    day, total = counter["day"], counter.get("total")
    if not _is_day(day) or (total is not None and not _is_day(total)):
        raise ValueError(explained(f"{FIELD} lleva day {day!r} y total {total!r}", reason,
                                   "usá números enteros desde 1"))
    if total is not None and day > total:
        raise ValueError(explained(f"{FIELD} dice día {day} de {total}", reason,
                                   "revisá day y total: el día no puede pasar el total"))
    return counter


def counter_text(counter):
    total = counter.get("total")
    return f"Día {counter['day']}" + (f" de {total}" if total is not None else "")


def _overlap_area(first, second):
    return (max(0, min(first[2], second[2]) - max(first[0], second[0]))
            * max(0, min(first[3], second[3]) - max(first[1], second[1])))


class SeriesCounter(Overlay):
    """Still from the first frame to the last: no entrance, no exit."""

    def __init__(self, counter, duration):
        super().__init__(0, duration)
        self.layout_label = counter_text(counter)
        self.words = []
        cursor = 0
        for text in self.layout_label.split():
            sprite = render_sprite(text, GROTESK, TEXT_SIZE, WHITE)
            self.words.append((sprite.image, cursor - (sprite.image.width - sprite.width) / 2))
            cursor += sprite.width + SPACE_EM * TEXT_SIZE
        self.left = self.top = 0
        box = self.box
        self.width = box[2] - box[0]
        self.translate(SAFE_LEFT + SIDE_GAP - box[0], SAFE_BOTTOM - BOTTOM_GAP - box[3])

    @property
    def box(self):
        boxes = [placed_ink_box(image, self.left + offset, self.top) for image, offset in self.words]
        return (min(box[0] for box in boxes), min(box[1] for box in boxes),
                max(box[2] for box in boxes), max(box[3] for box in boxes))

    def translate(self, delta_x, delta_y):
        self.left += delta_x
        self.top += delta_y

    def is_visible(self, time):
        return time >= self.start   # also the last frame, which can round past the measured duration

    def keep_off(self, faces):
        """Pick one side for the whole piece: the left one unless the face covers it more than the right one."""
        left = self.box
        shift = SAFE_RIGHT - SIDE_GAP - self.width - left[0]
        right = (left[0] + shift, left[1], left[2] + shift, left[3])
        covered = [sum(_overlap_area(side, face) for face in faces.values()) for side in (left, right)]
        if covered[1] < covered[0]:
            self.translate(shift, 0)

    def _draw(self, canvas, time):
        with lettering("text", self.layout_label, LetterLook(accent=False, weight=WEIGHT_BOLD)):
            for image, offset in self.words:
                paste_rgba(canvas, image, self.left + offset, self.top)
