"""Hand-painted icon interiors at three cells per original pixel, before the common contour pass."""
from math import cos, pi, sin

from pixel_assets import PIXEL_INK as INK, PIXEL_WHITE as WHITE, PIXEL_YELLOW as GOLD

CREAM = "#fff1a1"
AMBER = "#f29225"
COPPER = "#b75927"
LEATHER = "#924329"
HIDE = "#c76838"
TAN = "#ec9452"
SEAM = "#ffa968"
BROWN = "#592a29"
NAVY = "#22335c"
COBALT = "#2954af"
BLUE = "#3987ef"
CYAN = "#65defc"
ICE = "#c3f5ff"
LIME = "#8aef95"
MINT = "#27bf81"
PINE = "#08775f"
STEEL = "#8495b3"
SILVER = "#c3d2e6"
CHROME = "#ecf7ff"
SHADE = "#536381"
RED = "#e94046"
RUBY = "#a52142"
CORAL = "#ff8470"
CLEAR = (0, 0, 0, 0)


def _plate(draw, box, color, bevel=2):
    """Clip the four corner staircases without antialiasing."""
    left, top, right, bottom = box
    draw.polygon([(left+bevel, top), (right-bevel, top), (right, top+bevel), (right, bottom-bevel),
                  (right-bevel, bottom), (left+bevel, bottom), (left, bottom-bevel), (left, top+bevel)], color)


def _stud(draw, x, y):
    draw.ellipse((x-4, y-4, x+4, y+5), COPPER)
    draw.ellipse((x-4, y-4, x+4, y+3), GOLD)
    draw.rectangle((x-2, y-3, x+1, y-2), CREAM)
    draw.line((x+2, y, x+2, y+1), AMBER)


def _wallet(draw, funded=False):
    _plate(draw, (2, 18, 89, 74), LEATHER, 7)
    _plate(draw, (4, 20, 87, 57), TAN, 5)
    _plate(draw, (7, 24, 86, 42), BROWN, 4)
    if funded:
        draw.polygon([(11, 33), (7, 10), (64, 0), (71, 33)], PINE)
        draw.polygon([(10, 12), (62, 3), (65, 5), (67, 22), (13, 30)], LIME)
        draw.polygon([(14, 12), (59, 5), (63, 23), (16, 28)], MINT)
        draw.polygon([(16, 35), (21, 4), (84, 14), (80, 39)], PINE)
        draw.polygon([(19, 34), (23, 6), (82, 15), (78, 38)], LIME)
        draw.polygon([(22, 33), (25, 14), (31, 10), (74, 17), (79, 23), (76, 37)], MINT)
        draw.ellipse((39, 13, 62, 36), PINE)
        draw.ellipse((42, 15, 59, 34), GOLD)
        draw.line((47, 19, 53, 20), PINE, width=2)
        draw.line([(47, 19), (46, 23), (52, 25), (51, 29), (45, 28)], PINE, width=2)
        draw.line((50, 17, 48, 30), PINE)
        for x, y in ((30, 21), (69, 27)):
            draw.ellipse((x-3, y-3, x+3, y+3), PINE)
            draw.ellipse((x-1, y-1, x+1, y+1), LIME)
    _plate(draw, (0, 30, 90, 80), BROWN, 6)
    _plate(draw, (0, 29, 88, 76), LEATHER, 6)
    _plate(draw, (0, 29, 86, 72), HIDE, 5)
    draw.polygon([(0, 34), (5, 29), (81, 29), (84, 32), (6, 32), (2, 36), (2, 67), (0, 65)], TAN)
    draw.line((6, 30, 51, 30), CREAM)
    for x in range(8, 81, 7):
        draw.line((x, 37, x+3, 37), SEAM)
        draw.line((x, 67, x+3, 67), SEAM)
    for y in range(42, 65, 7):
        draw.line((5, y, 5, y+3), SEAM)
    _plate(draw, (54, 44, 95, 64), BROWN, 5)
    _plate(draw, (55, 42, 95, 61), LEATHER, 5)
    _plate(draw, (56, 42, 92, 57), COPPER, 4)
    draw.line((60, 43, 89, 43), TAN)
    _stud(draw, 67, 51)


def _person(draw, left, skin, hair, shirt, shade, style):
    """A profile in a queue. The face, arm and shoes all point toward the counter."""
    def box(x0, y0, x1, y1, color):
        draw.rectangle((left+x0, y0, left+x1, y1), color)

    box(6, 44, 12, 65, NAVY)
    box(15, 44, 20, 65, SHADE)
    box(15, 62, 20, 65, NAVY)
    box(6, 65, 15, 68, INK)
    box(15, 65, 24, 68, INK)
    box(7, 65, 12, 66, SILVER)
    box(16, 65, 20, 66, SILVER)
    _plate(draw, (left+3, 29, left+21, 49), shade, 4)
    _plate(draw, (left+6, 28, left+21, 46), shirt, 3)
    box(11, 24, 17, 30, skin)
    box(14, 30, 18, 31, WHITE)
    box(11, 36, 13, 44, shade)
    box(13, 41, 22, 44, shade)
    box(14, 39, 22, 42, shirt)
    box(22, 39, 25, 43, skin)
    _plate(draw, (left+6, 9, left+22, 26), skin, 3)
    box(21, 18, 24, 20, skin)
    box(18, 15, 19, 18, INK)
    box(18, 23, 21, 23, BROWN)
    _plate(draw, (left+3, 6, left+21, 14), hair, 3)
    box(3, 11, 8, 23, hair)
    box(8, 11, 13, 16, hair)
    box(7, 17, 10, 20, skin)
    if style == "curl":
        for x, y in ((3, 11), (7, 6), (13, 5), (19, 7)):
            draw.ellipse((left+x-3, y-3, left+x+4, y+4), hair)
        box(13, 16, 22, 16, INK)
        box(16, 17, 21, 20, ICE)
        box(18, 17, 19, 18, INK)
    elif style == "bun":
        draw.ellipse((left, 1, left+10, 11), hair)
        box(4, 9, 7, 10, GOLD)
        box(9, 21, 10, 23, GOLD)
        _plate(draw, (left, 32, left+7, 46), NAVY)
        box(1, 34, 3, 42, BLUE)
    else:
        box(11, 4, 23, 10, hair)
        box(9, 8, 18, 9, HIDE)
        box(12, 32, 13, 39, CREAM)
        box(23, 33, 27, 39, WHITE)
        box(24, 35, 26, 36, BLUE)


def _queue(draw, full=False):
    _plate(draw, (94, 0, 123, 68), NAVY, 3)
    _plate(draw, (94, 0, 121, 65), COBALT, 3)
    draw.rectangle((95, 3, 96, 62), BLUE)
    _plate(draw, (98, 4, 118, 14), INK)
    draw.rectangle((102, 8, 114, 10), MINT)
    draw.polygon([(111, 6), (115, 9), (111, 12)], LIME)
    draw.rectangle((98, 17, 118, 35), BLUE)
    draw.polygon([(98, 17), (116, 17), (99, 34), (98, 34)], CYAN)
    draw.line((102, 34, 118, 18), ICE, width=2)
    draw.rectangle((97, 32, 118, 35), NAVY)
    draw.rectangle((89, 36, 125, 42), LEATHER)
    draw.rectangle((89, 36, 125, 39), TAN)
    draw.rectangle((90, 36, 124, 36), CREAM)
    draw.rectangle((101, 50, 115, 53), NAVY)
    draw.line((101, 54, 115, 54), BLUE)
    _person(draw, 60, "#ffd2a3", BROWN, AMBER, COPPER, "ticket")
    if full:
        _person(draw, 30, "#c77b4f", INK, MINT, PINE, "curl")
        _person(draw, 0, "#ffbe8d", BROWN, BLUE, COBALT, "bun")


def _processor(draw, active=False):
    for pin in range(17, 70, 10):
        for low, high in ((0, 12), (71, 83)):
            draw.rectangle((low, pin, high, pin+4), STEEL)
            draw.rectangle((pin, low, pin+4, high), STEEL)
            draw.line((low, pin, high, pin), CHROME, width=2)
            draw.line((pin, low, pin, high), CHROME, width=2)
    _plate(draw, (9, 10, 75, 75), NAVY, 5)
    _plate(draw, (9, 8, 73, 71), COBALT, 5)
    _plate(draw, (10, 8, 71, 69), BLUE, 4)
    draw.line((15, 9, 65, 9), CYAN, width=2)
    _plate(draw, (15, 14, 68, 65), NAVY, 4)
    _plate(draw, (18, 17, 65, 62), INK, 3)
    trace, node = (CYAN, GOLD) if active else (SHADE, STEEL)
    for x, y in ((25, 25), (57, 25), (25, 54), (57, 54)):
        elbow = 34 if x < 40 else 49
        draw.line([(x, y), (elbow, y), (41, 40)], trace, width=3)
        _plate(draw, (x-3, y-3, x+3, y+3), node, 1)
    draw.line((21, 40, 61, 40), trace, width=2)
    _plate(draw, (34, 32, 48, 47), COBALT, 3)
    _plate(draw, (36, 34, 46, 45), node, 2)
    if active:
        draw.rectangle((39, 37, 43, 42), WHITE)
        _sparkle(draw, 70, 16, 16)
        _sparkle(draw, 56, 5, 4)


def _sparkle(draw, x, y, size):
    draw.polygon([(x, y-size), (x+size//4, y-size//4), (x+size, y), (x+size//4, y+size//4),
                  (x, y+size), (x-size//4, y+size//4), (x-size, y), (x-size//4, y-size//4)], GOLD)
    draw.line((x, y-size//2, x, y+size//2), WHITE, width=2)
    draw.line((x-size//2, y, x+size//2, y), WHITE, width=2)


def _mood(draw, calm=False):
    draw.ellipse((0, 0, 77, 77), AMBER)
    draw.ellipse((0, 0, 74, 70), GOLD)
    draw.arc((5, 4, 66, 62), 207, 274, CREAM, width=4)
    draw.ellipse((9, 26, 12, 29), CREAM)
    for left in (15, 45):
        if calm:
            draw.arc((left, 21, left+16, 37), 0, 180, INK, width=4)
            draw.arc((left+2, 17, left+15, 26), 185, 350, COPPER, width=2)
        else:
            draw.line((left, 27 if left == 15 else 21, left+14, 21 if left == 15 else 27), COPPER, width=3)
            draw.ellipse((left+5, 30, left+12, 43), INK)
            draw.rectangle((left+6, 31, left+8, 34), WHITE)
        draw.ellipse((left-3, 44, left+8, 49), "#f47c48")
    if calm:
        draw.arc((23, 34, 54, 57), 5, 175, INK, width=4)
    else:
        draw.arc((25, 51, 52, 67), 190, 350, INK, width=4)
        draw.polygon([(72, 5), (63, 21), (80, 21)], BLUE)
        draw.ellipse((63, 16, 80, 31), BLUE)
        draw.polygon([(72, 7), (64, 22), (77, 22)], CYAN)
        draw.ellipse((64, 17, 77, 28), CYAN)
        draw.line((70, 15, 67, 21), WHITE, width=2)


def _warning(draw):
    for inset, color in [(0, COPPER), (2, AMBER), (6, CREAM), (9, GOLD)]:
        top = inset * 2
        bottom = 71 - inset
        draw.polygon([(37, top), (43, top), (80-inset, bottom-8), (80-inset, bottom-3),
                      (77-inset, bottom), (3+inset, bottom), (inset, bottom-3), (inset, bottom-8)], color)
    _plate(draw, (35, 24, 45, 45), INK)
    draw.ellipse((35, 49, 45, 59), INK)


def _gear(draw):
    for offset, color in [(3, SHADE), (0, CHROME), (1, SILVER)]:
        points = []
        for index in range(8):
            for phase, radius in [(-.5, 27), (-.23, 27), (-.18, 36), (.18, 36), (.23, 27)]:
                angle = (index+phase)*pi/4
                points.append((round(37+radius*cos(angle)), round(35+offset+radius*sin(angle))))
        draw.polygon(points, color)
    draw.ellipse((12, 11, 62, 61), STEEL)
    draw.ellipse((14, 15, 60, 60), SILVER)
    for x, y in [(37, 18), (37, 55), (19, 36), (55, 36)]:
        draw.ellipse((x-3, y-3, x+3, y+4), WHITE)
        draw.ellipse((x-3, y-3, x+3, y+2), SHADE)
    draw.ellipse((23, 23, 51, 51), SHADE)
    draw.ellipse((23, 21, 51, 49), CHROME)
    draw.ellipse((27, 25, 47, 45), STEEL)
    draw.ellipse((28, 28, 46, 45), CLEAR)


def _briefcase(draw):
    _plate(draw, (24, 0, 59, 21), BROWN, 5)
    _plate(draw, (26, 1, 57, 8), TAN, 3)
    _plate(draw, (31, 8, 52, 19), CLEAR)
    for left in (22, 51):
        _plate(draw, (left, 12, left+10, 18), GOLD)
    _plate(draw, (0, 16, 83, 65), LEATHER, 5)
    _plate(draw, (2, 18, 79, 61), HIDE, 4)
    _plate(draw, (0, 16, 83, 43), BROWN, 5)
    _plate(draw, (0, 16, 82, 40), TAN, 5)
    draw.rectangle((5, 17, 76, 18), SEAM)
    for left in (11, 64):
        draw.rectangle((left, 16, left+8, 62), LEATHER)
        draw.rectangle((left+1, 17, left+2, 39), HIDE)
        _plate(draw, (left-1, 35, left+9, 46), AMBER)
        _plate(draw, (left, 35, left+8, 44), GOLD)
        draw.rectangle((left+2, 38, left+6, 41), BROWN)
    _plate(draw, (31, 31, 52, 51), BROWN, 4)
    _plate(draw, (32, 30, 51, 48), CREAM, 3)
    _plate(draw, (33, 33, 50, 48), GOLD)
    draw.ellipse((39, 35, 44, 40), INK)
    draw.rectangle((40, 40, 43, 44), INK)


def _magnifier(draw):
    draw.line((44, 44, 74, 74), SHADE, 11)
    draw.polygon([(50, 61), (61, 50), (80, 69), (80, 73), (73, 80), (69, 80)], NAVY)
    draw.line((57, 57, 75, 75), COBALT, 10)
    draw.line((60, 54, 77, 71), BLUE, 4)
    draw.line((53, 64, 64, 53), GOLD, 4)
    for box, color in [((0, 0, 59, 60), SHADE), ((0, 0, 57, 57), CHROME),
                       ((2, 2, 57, 57), SILVER), ((6, 6, 52, 52), NAVY),
                       ((8, 9, 50, 51), BLUE), ((9, 12, 48, 50), CYAN)]:
        draw.ellipse(box, color)
    draw.arc((13, 14, 46, 47), 180, 256, WHITE, width=4)
    draw.arc((12, 11, 44, 45), 15, 78, ICE, width=3)
    _sparkle(draw, 34, 22, 6)


def _book(draw):
    _plate(draw, (6, 0, 65, 77), NAVY, 5)
    _plate(draw, (9, 58, 62, 74), SILVER, 4)
    draw.rectangle((14, 62, 62, 72), WHITE)
    draw.line((17, 69, 61, 69), SILVER)
    draw.polygon([(40, 63), (52, 63), (52, 77), (46, 72), (40, 77)], RED)
    _plate(draw, (6, 0, 65, 64), COBALT, 5)
    _plate(draw, (7, 0, 64, 61), BLUE, 4)
    draw.rectangle((16, 0, 19, 61), COBALT)
    draw.rectangle((10, 3, 11, 60), CYAN)
    for top in (9, 49):
        draw.rectangle((7, top, 15, top+3), GOLD)
    _plate(draw, (24, 7, 59, 54), GOLD, 3)
    _plate(draw, (26, 9, 57, 52), COBALT)
    _sparkle(draw, 42, 26, 10)
    draw.rectangle((32, 41, 51, 43), GOLD)


def _alarm_clock(draw):
    for left, direction in [(21, -1), (62, 1)]:
        draw.line((left, 75, left+9*direction, 90), SHADE, 9)
        draw.line((left, 74, left+8*direction, 89), SILVER, 4)
        draw.line((left, 28, left+8*direction, 12), STEEL, 7)
        center = left+6*direction
        draw.pieslice((center-15, 0, center+15, 33), 180+direction*35, 360+direction*35, AMBER)
        draw.pieslice((center-14, 0, center+14, 30), 180+direction*35, 360+direction*35, GOLD)
        draw.arc((center-11, 3, center+10, 27), 200, 260, CREAM, width=3)
    draw.rectangle((39, 6, 44, 16), STEEL)
    _plate(draw, (33, 4, 50, 9), CHROME)
    for box, color in [((4, 12, 79, 87), RUBY), ((4, 12, 77, 83), RED), ((11, 19, 71, 79), BROWN),
                       ((13, 21, 69, 77), SILVER), ((14, 24, 68, 77), WHITE)]:
        draw.ellipse(box, color)
    draw.arc((7, 15, 73, 80), 188, 265, CORAL, width=3)
    for index in range(12):
        angle = index*pi/6
        draw.line([(round(41+radius*cos(angle)), round(49+radius*sin(angle))) for radius in (21, 25)],
                  NAVY if index%3 == 0 else STEEL, width=3)
    draw.line([(29, 40), (41, 49), (54, 34)], INK, width=5)
    draw.line((41, 49, 36, 68), RED, width=2)
    draw.ellipse((37, 45, 45, 53), RED)


FINE_ICONS = {
    "wallet": _wallet, "wallet_cash": lambda draw: _wallet(draw, True),
    "client": _queue, "queue": lambda draw: _queue(draw, True),
    "processor": _processor, "processor_active": lambda draw: _processor(draw, True),
    "worried": _mood, "relieved": lambda draw: _mood(draw, True),
    "warning": _warning, "gear": _gear, "briefcase": _briefcase,
    "magnifier": _magnifier, "book": _book, "alarm_clock": _alarm_clock,
}
