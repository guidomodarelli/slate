"""Pixel documents, conversations and tasks. Draw at native resolution, with no text below icon size."""
from functools import partial

from fine_icons import (AMBER, BLUE, CHROME, COBALT, COPPER, CORAL, CREAM, GOLD, INK, LIME,
                        MINT, NAVY, PINE, RED, RUBY, SHADE, SILVER, STEEL, WHITE, _plate)
from pixel_assets import PIXEL_RED, PIXEL_FACE
from pixel_robot import speaker_head

GREEN = (60, 190, 90, 255)
PIXEL_GLYPHS = {
    "P": ("111", "101", "111", "100", "100"),
    "D": ("110", "101", "101", "101", "110"),
    "F": ("111", "100", "110", "100", "100"),
    "H": ("101", "101", "111", "101", "101"),
    "O": ("111", "101", "101", "101", "111"),
    "R": ("110", "101", "110", "101", "101"),
    "A": ("010", "101", "111", "101", "101"),
    "S": ("111", "100", "111", "001", "111"),
}
CHECK_START = (17, 58)
CHECK_CORNER = (28, 69)
CHECK_END = (48, 46)


def _label(draw, word, left, top, size):
    for index, letter in enumerate(word):
        for row, bits in enumerate(PIXEL_GLYPHS[letter]):
            for column, bit in enumerate(bits):
                if bit == "1":
                    x = left + (index*4+column)*size
                    y = top + row*size
                    draw.rectangle((x, y, x+size-1, y+size-1), WHITE)


def _sheet(draw):
    draw.polygon([(2, 0), (48, 0), (65, 17), (65, 87), (63, 89), (2, 89), (0, 87), (0, 2)], SHADE)
    draw.polygon([(2, 0), (48, 0), (64, 17), (64, 84), (62, 86), (2, 86), (0, 84), (0, 2)], SILVER)
    draw.polygon([(2, 0), (47, 0), (60, 16), (60, 80), (58, 82), (2, 82), (0, 80), (0, 2)], PIXEL_FACE)
    draw.polygon([(44, 0), (47, 0), (64, 17), (64, 21), (47, 21), (44, 18)], STEEL)
    draw.polygon([(46, 0), (48, 0), (65, 17), (48, 17), (46, 15)], CHROME)
    draw.line((47, 1, 62, 16), WHITE, width=2)


def _lines(draw, top, ends):
    for index, right in enumerate(ends):
        y = top + 9*index
        _plate(draw, (8, y, right, y+3), STEEL, 1)


def _contract(draw, signed=True):
    _sheet(draw)
    _plate(draw, (8, 10, 36, 15), NAVY)
    _lines(draw, 25, (52, 43, 49, 35))
    draw.line((7, 74, 34, 74), SHADE, width=2)
    if signed:
        draw.line([(7, 68), (17, 60), (14, 70), (25, 64), (25, 68), (33, 66)], NAVY, width=3)
        draw.polygon([(39, 70), (37, 82), (44, 78), (50, 82), (54, 70)], RUBY)
        draw.ellipse((34, 51, 58, 75), RUBY)
        draw.ellipse((36, 52, 56, 72), RED)
        draw.ellipse((39, 55, 53, 69), PIXEL_RED, outline=CORAL, width=2)
        draw.line((42, 61, 50, 61), CREAM, width=2)


def _report(draw):
    _sheet(draw)
    _plate(draw, (8, 10, 36, 15), NAVY)
    for index, (top, color) in enumerate(((44, COBALT), (28, MINT), (37, BLUE), (24, AMBER))):
        left = 9 + index*12
        draw.rectangle((left, top, left+8, 56), color)
    draw.line((7, 57, 55, 57), NAVY, width=2)
    _lines(draw, 65, (53, 38))


def _seal(draw, progress=1.):
    """Draw a short descending stroke followed by a longer rising stroke with a common vertex."""
    draw.ellipse((6, 32, 59, 85), PINE)
    draw.ellipse((7, 31, 57, 81), GREEN)
    draw.arc((9, 33, 55, 79), 199, 295, LIME, width=2)
    for origin, target, fraction in ((CHECK_START, CHECK_CORNER, progress*3),
                                     (CHECK_CORNER, CHECK_END, (progress*3-1)/2)):
        if fraction <= 0:
            break
        tip = tuple(round(start+(end-start)*min(1, fraction)) for start, end in zip(origin, target))
        draw.line([origin, tip], WHITE, width=9)
        for x, y in (origin, tip):
            draw.ellipse((x-4, y-4, x+4, y+4), WHITE)


def review_page(draw, progress=None):
    _sheet(draw)
    _plate(draw, (8, 8, 36, 13), NAVY)
    _lines(draw, 22, (47, 35, 50, 44, 35, 45))
    if progress is not None:
        _seal(draw, progress)


def _pdf(draw, checked=False):
    _sheet(draw)
    _plate(draw, (3, 8, 45, 31), RUBY)
    _plate(draw, (3, 7, 44, 29), PIXEL_RED)
    _label(draw, "PDF", 9, 12, 3)
    _lines(draw, 39, (50, 39, 54, 44))
    if checked:
        _seal(draw)


def _ticket(draw):
    _plate(draw, (0, 0, 59, 89), SILVER, 3)
    _plate(draw, (0, 0, 56, 86), PIXEL_FACE, 3)
    _plate(draw, (0, 0, 59, 17), PIXEL_RED, 2)
    draw.rectangle((7, 6, 34, 10), WHITE)
    draw.rectangle((46, 3, 49, 9), WHITE)
    draw.rectangle((46, 12, 49, 14), WHITE)
    draw.polygon([(10, 39), (18, 23), (41, 23), (49, 39)], NAVY)
    draw.polygon([(17, 36), (21, 27), (38, 27), (42, 36)], CHROME)
    draw.polygon([(18, 35), (21, 28), (29, 28), (23, 35)], SILVER)
    for x in (10, 40):
        _plate(draw, (x, 43, x+8, 55), INK)
    _plate(draw, (6, 37, 52, 50), NAVY, 3)
    for x in (10, 41):
        draw.rectangle((x, 41, x+7, 44), GOLD)
    draw.rectangle((23, 44, 35, 47), WHITE)
    _lines(draw, 60, (49,))
    for x in (6, 9, 14, 18, 21, 25, 31, 34, 39, 42, 47, 50):
        draw.rectangle((x, 70, x+x%3, 81), INK)


def _chat(draw, rows):
    height = 21 + 9*rows
    _plate(draw, (0, 0, 83, height), COBALT, 7)
    _plate(draw, (0, 0, 80, height-4), CHROME, 7)
    draw.polygon([(12, height-5), (8, height+11), (30, height-5)], COBALT)
    draw.polygon([(11, height-6), (11, height+5), (27, height-6)], CHROME)
    for index in range(rows):
        y = 11+9*index
        _plate(draw, (10, y, (68, 53, 60)[index%3], y+4), NAVY, 1)


def _folder(draw):
    _plate(draw, (0, 0, 36, 28), AMBER, 4)
    _plate(draw, (0, 9, 82, 69), COPPER, 4)
    _plate(draw, (2, 10, 80, 65), AMBER, 4)
    _plate(draw, (7, 14, 75, 55), WHITE)
    draw.line((13, 20, 50, 20), STEEL, width=2)
    draw.line((13, 25, 68, 25), STEEL, width=2)
    draw.polygon([(0, 68), (6, 32), (41, 32), (48, 26), (87, 26), (89, 30), (83, 68), (80, 71), (4, 71)], COPPER)
    draw.polygon([(0, 65), (6, 31), (41, 31), (48, 25), (86, 25), (89, 29), (82, 64), (78, 68), (3, 68)], GOLD)
    draw.line([(4, 52), (8, 33), (43, 33), (49, 27), (84, 27)], CREAM, width=2)
    draw.polygon([(13, 46), (40, 46), (38, 56), (11, 56)], AMBER)
    draw.polygon([(13, 44), (40, 44), (38, 53), (11, 53)], WHITE)


def _clock(draw):
    """Fixed hands throughout the task sequence. Do not imply extra time or a numeric saving."""
    for bounds, color in (((50, 32, 107, 89), INK), ((53, 35, 104, 86), AMBER),
                          ((54, 35, 103, 83), GOLD), ((58, 39, 99, 80), WHITE)):
        draw.ellipse(bounds, color)
    for x, y in ((78, 43), (78, 76), (62, 60), (95, 60)):
        draw.rectangle((x-1, y-1, x+1, y+1), STEEL)
    draw.line([(78, 47), (78, 60), (87, 66)], NAVY, width=5)
    draw.ellipse((75, 57, 81, 63), RED)


def _tasks(draw, count, clock=True):
    _plate(draw, (0, 5, 68, 89), COBALT, 5)
    _plate(draw, (0, 5, 65, 86), BLUE, 5)
    _plate(draw, (5, 10, 60, 81), PIXEL_FACE)
    _plate(draw, (17, 3, 49, 16), NAVY, 3)
    _plate(draw, (19, 4, 47, 13), STEEL)
    _plate(draw, (25, 0, 41, 11), SILVER, 4)
    draw.rectangle((30, 4, 36, 6), SHADE)
    for index in range(3):
        y = 22+20*index
        _plate(draw, (10, y, 25, y+15), PINE if index < count else STEEL)
        _plate(draw, (12, y+2, 23, y+13), WHITE)
        if index < count:
            draw.line([(12, y+6), (17, y+11), (27, y-1)], PINE, width=4)
        _plate(draw, (32, y+5, 52 if index == 0 or not clock else 46, y+9), NAVY, 1)
    if clock:
        _clock(draw)


def _agenda(draw):
    _plate(draw, (0, 9, 71, 89), RUBY, 5)
    _plate(draw, (0, 5, 70, 84), PIXEL_FACE, 4)
    _plate(draw, (0, 5, 70, 26), RED, 4)
    draw.rectangle((0, 20, 70, 27), PIXEL_RED)
    for x in (12, 53):
        _plate(draw, (x-1, 0, x+6, 16), INK)
        _plate(draw, (x, 0, x+4, 13), SILVER)
    for row in range(3):
        for column in range(4):
            x, y = 7+15*column, 35+16*row
            _plate(draw, (x, y, x+10, y+10), SILVER)
    draw.ellipse((18, 47, 36, 65), RED)
    draw.line([(22, 55), (26, 59), (32, 51)], WHITE, width=3)


def _phone(draw):
    _plate(draw, (0, 0, 55, 101), STEEL, 7)
    _plate(draw, (2, 1, 53, 98), INK, 6)
    _plate(draw, (5, 5, 50, 93), CHROME, 4)
    _plate(draw, (15, 4, 40, 10), INK, 3)
    draw.line((20, 96, 34, 96), WHITE)
    for index, y in enumerate((22, 43, 64)):
        offset = 6 * (index % 2)
        _plate(draw, (9+offset, y, 39+offset, y+14), BLUE if offset else SILVER, 3)
        draw.line((13+offset, y+7, 33+offset, y+7), WHITE if offset else SHADE, width=2)
    draw.ellipse((35, 3, 71, 39), RUBY)
    draw.ellipse((36, 3, 70, 36), RED)
    _plate(draw, (50, 9, 56, 22), WHITE)
    draw.rectangle((51, 26, 55, 30), WHITE)


def _hours(draw):
    _plate(draw, (0, 0, 92, 86), COBALT, 4)
    _plate(draw, (1, 0, 89, 83), WHITE, 4)
    _plate(draw, (0, 0, 92, 27), NAVY, 4)
    _label(draw, "HORAS", 18, 6, 3)
    for x in (9, 51, 70):
        draw.line((x, 29, x, 77), SILVER, width=2)
    for y in (42, 59, 76):
        draw.line((9, y, 83, y), SILVER, width=2)
        draw.rectangle((15, y-9, 39, y-6), STEEL)
        draw.line((55, y-9, 60, y-5, 66, y-12), PINE, width=3)


def _reply(draw, left, top, dots=3):
    _plate(draw, (left, top, left+55, top+33), INK, 7)
    _plate(draw, (left+2, top+1, left+54, top+30), AMBER, 6)
    _plate(draw, (left+2, top+1, left+53, top+27), GOLD, 6)
    draw.polygon([(left+9, top+27), (left+6, top+42), (left+26, top+27)], INK)
    draw.polygon([(left+11, top+25), (left+10, top+37), (left+25, top+25)], GOLD)
    for offset in (14, 28, 42)[:dots]:
        draw.ellipse((left+offset-4, top+11, left+offset+3, top+18), INK)


def robot_conversation(draw, progress=0):
    """The eyes lead the reply. Keep the silhouette still while the dots appear."""
    face = speaker_head(looking_at_reply=progress > 0)
    for y in range(face.height):
        for x in range(face.width):
            color = face.getpixel((x, y))
            if color[3]:
                draw.point((x, 96-face.height+y), color)
    if progress >= .25:
        _reply(draw, 73, 0, sum(progress >= beat for beat in (.4, .65, .9)))


def _dialogue(draw, reply=False):
    _plate(draw, (0, 0, 72, 51), COBALT, 7)
    _plate(draw, (0, 0, 70, 48), CHROME, 7)
    draw.polygon([(10, 47), (7, 63), (29, 47)], CHROME)
    for y in (12, 30):
        draw.rectangle((14, y, 29, y+4), NAVY)
    draw.rectangle((19, 15, 24, 32), NAVY)
    draw.line([(35, 34), (43, 13), (48, 13), (55, 34)], NAVY, width=5)
    draw.line((38, 26, 52, 26), NAVY, width=4)
    if reply:
        _reply(draw, 46, 38)


FINE_DOCUMENTS = {
    "contract": _contract, "contract_blank": partial(_contract, signed=False),
    "report": _report, "review_page": review_page, "report_checked": partial(review_page, progress=1.),
    "pdf_file": _pdf, "pdf_ready": partial(_pdf, checked=True), "traffic_ticket": _ticket,
    "folder": _folder, "agenda": _agenda, "hours_table": _hours, "phone_unread": _phone,
    "chat_short": partial(_chat, rows=1), "chat": partial(_chat, rows=3), "chat_long": partial(_chat, rows=6),
    "tasks_pending": partial(_tasks, count=0, clock=False),
    "checklist": partial(_tasks, count=3, clock=False), "tasks_open": partial(_tasks, count=0),
    "tasks_first": partial(_tasks, count=1), "tasks_next": partial(_tasks, count=2),
    "tasks_done": partial(_tasks, count=3), "robot_head": robot_conversation,
    "robot_reply": partial(robot_conversation, progress=1),
    "dialogue": _dialogue, "dialogue_reply": partial(_dialogue, reply=True),
}
