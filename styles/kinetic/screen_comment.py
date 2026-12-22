"""The comment a reel answers, drawn as a comment bubble at the top during the first sentences.

How it lives with the hook title: both use the space above the face, so they take turns. The comment opens the reel
(it is there from frame zero, without an entrance, because it is what makes the first sentence understandable) and the
title enters when it leaves, with all of its time. The author is never named: where the user name goes there is a
covered bar. The text is never cut: what does not fit in MAX_LINES is rejected before rendering.
"""
from functools import lru_cache

from PIL import Image, ImageDraw

import kinetic_paths  # noqa: F401
from constants import FONT_UI, INK
from layout_checks import face_cover_share
from motion import clamp01, ease_out_cubic, paste_rgba
from overlays import LEAVE_SECONDS, Overlay
from reel_contracts import COMMENT_LABEL_PREFIX
from results import explained
from safe_layout import SAFE_LEFT, SAFE_TOP, UPPER_CENTER_X, UPPER_RIGHT
from thresholds import GRAPHIC_FACE_COVER_RATIO
from typography import draw_text_with_emoji, load_font, text_length_with_emoji, wrap_text_with_emoji

FIELD = "comment"
# The comment stays about four seconds; the first sentence that goes past them keeps it until it ends, up to the limit.
TARGET_SECONDS = 4.0
LIMIT_SECONDS = 6.0
SENTENCE_ENDINGS = (".", "?", "!", "…")
CLOSING_MARKS = "»”\"')*"

MAX_LINES = 3
TEXT_SIZE = 46                  # about 17 px on a 390 px wide phone, the size Instagram uses for comments
LINE_ADVANCE = 58
PADDING = 30
TOP_INSET = 10
AVATAR = 54
NAME_BAR = (230, 24)
HEADER_GAP = 18
RADIUS = 36
SUPERSAMPLING = 3
BUBBLE_COLOR = (255, 255, 255, 255)
COVERED_COLOR = (142, 146, 154, 255)
AVATAR_COLOR = (206, 209, 215, 255)
MAX_WIDTH = UPPER_RIGHT - SAFE_LEFT - 20


def read_comment(job):
    """The validated comment text of a job, or None. Runs before any measurement of the video."""
    comment = job.get(FIELD)
    if comment is None:
        return None
    if not isinstance(comment, dict) or set(comment) != {"text"} or not isinstance(comment["text"], str) \
            or not comment["text"].strip():
        raise ValueError(explained(
            f"{FIELD} no trae solo el texto del comentario",
            "el globo saldría vacío o con datos de quien lo escribió, que nunca se muestran",
            f'escribí {FIELD} como {{"text": "…"}}, sin el nombre de usuario'))
    text = " ".join(comment["text"].split())
    _wrapped(text)
    return text


def _wrapped(text):
    font = load_font(FONT_UI, TEXT_SIZE)
    lines = wrap_text_with_emoji(text, font, MAX_WIDTH - 2 * PADDING)
    if len(lines) > MAX_LINES or any(text_length_with_emoji(line, font) > MAX_WIDTH - 2 * PADDING for line in lines):
        raise ValueError(explained(
            f"{FIELD} no entra en {MAX_LINES} renglones ({len(lines)} con «{text[:40]}…»)",
            "con letra más chica no se lee en el celular y cortarlo cambia lo que dijo la persona",
            "dejá solo la parte del comentario a la que se responde"))
    return lines


def comment_end(words, duration):
    """The end of the first sentence that goes past TARGET_SECONDS, or TARGET_SECONDS if that one ends too late."""
    for word in words:
        if word["end"] >= TARGET_SECONDS and word["word"].rstrip(CLOSING_MARKS).endswith(SENTENCE_ENDINGS):
            if word["end"] <= LIMIT_SECONDS:
                return min(word["end"], duration)
            break
    return min(TARGET_SECONDS, duration)


@lru_cache(maxsize=4)
def _bubble(lines):
    font = load_font(FONT_UI, TEXT_SIZE)
    text_width = max(text_length_with_emoji(line, font) for line in lines)
    header = AVATAR + HEADER_GAP + NAME_BAR[0]
    width = round(max(text_width, header) + 2 * PADDING)
    height = 2 * PADDING + AVATAR + HEADER_GAP + LINE_ADVANCE * len(lines)
    scale = SUPERSAMPLING
    shapes = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(shapes)

    def box(left, top, right, bottom):
        return [left * scale, top * scale, right * scale - 1, bottom * scale - 1]
    draw.rounded_rectangle(box(0, 0, width, height), RADIUS * scale, fill=BUBBLE_COLOR)
    draw.ellipse(box(PADDING, PADDING, PADDING + AVATAR, PADDING + AVATAR), fill=AVATAR_COLOR)
    bar_left, bar_top = PADDING + AVATAR + HEADER_GAP, PADDING + (AVATAR - NAME_BAR[1]) // 2
    draw.rounded_rectangle(box(bar_left, bar_top, bar_left + NAME_BAR[0], bar_top + NAME_BAR[1]), 6 * scale,
                           fill=COVERED_COLOR)
    bubble = shapes.resize((width, height), Image.Resampling.LANCZOS)
    for index, line in enumerate(lines):
        draw_text_with_emoji(bubble, (PADDING, PADDING + AVATAR + HEADER_GAP + index * LINE_ADVANCE), line, font, INK)
    return bubble


class ScreenComment(Overlay):
    """The bubble itself: whole and still from frame zero, it only shrinks to leave."""

    def __init__(self, text, end):
        super().__init__(0, end)
        self.lines = tuple(_wrapped(text))
        self.layout_label = f"{COMMENT_LABEL_PREFIX}{text}"
        self.image = _bubble(self.lines)
        self.center_x = UPPER_CENTER_X
        self.top = SAFE_TOP + TOP_INSET

    @property
    def box(self):
        left = round(self.center_x - self.image.width / 2)
        return left, self.top, left + self.image.width, self.top + self.image.height

    def translate(self, delta_x, delta_y):
        self.center_x += delta_x
        self.top += delta_y

    def check_faces(self, faces):
        """Same measure and threshold as the verifier («Cara»), before spending a render."""
        worst = max((face_cover_share(self.box, face) for face in faces.values()), default=0)
        if worst >= GRAPHIC_FACE_COVER_RATIO:
            raise ValueError(explained(
                f"el globo de {FIELD} tapa el {worst * 100:.0f} % de la cara",
                "en esa toma la cara llega hasta arriba y el comentario no la puede tapar",
                "acortá el comentario a menos renglones o usá una toma con más aire sobre la cabeza"))

    def _draw(self, canvas, time):
        presence = ease_out_cubic(clamp01((self.end - time) / LEAVE_SECONDS))
        width, height = (round(side * presence) for side in self.image.size)
        if min(width, height) > 0:
            image = self.image if presence == 1 else self.image.resize((width, height), Image.Resampling.BICUBIC)
            paste_rgba(canvas, image, round(self.center_x - width / 2), self.top)
