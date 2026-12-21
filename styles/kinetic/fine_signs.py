"""Fine-grid symbols for the kinetic renderer, before outline and shadow."""
from fine_icons import (AMBER, BLUE, BROWN, CHROME, CLEAR, COBALT, COPPER, CORAL, CREAM, CYAN,
                        GOLD, HIDE, INK, LEATHER, LIME, MINT, NAVY, PINE, RED, RUBY,
                        SHADE, SILVER, STEEL, TAN, WHITE, _plate, _stud)


def _scales(draw):
    _plate(draw, (43, 1, 52, 77), AMBER)
    draw.rectangle((44, 3, 49, 74), GOLD)
    draw.rectangle((44, 23, 45, 66), CREAM)
    _plate(draw, (40, 66, 55, 73), GOLD)
    _plate(draw, (33, 72, 62, 80), LEATHER, 3)
    _plate(draw, (27, 77, 68, 86), BROWN, 3)
    _plate(draw, (27, 77, 68, 82), HIDE)
    draw.line((30, 77, 63, 77), TAN)
    _plate(draw, (9, 12, 86, 18), AMBER)
    draw.rectangle((11, 12, 84, 15), GOLD)
    draw.line((13, 12, 80, 12), CREAM)
    draw.ellipse((41, 0, 54, 13), GOLD)
    draw.ellipse((40, 8, 55, 23), COPPER)
    _stud(draw, 47, 15)
    for left in (0, 57):
        draw.line([(left+2, 47), (left+19, 16), (left+36, 47)], STEEL, width=3)
        draw.line((left+2, 46, left+18, 16), CHROME)
        _stud(draw, left+19, 15)
        for bottom, color in [(62, COPPER), (59, AMBER), (56, GOLD)]:
            draw.pieslice((left, 92-bottom, left+38, bottom), 0, 180, color)
        draw.rectangle((left, 45, left+38, 48), GOLD)
        draw.line((left+1, 45, left+36, 45), CREAM, 2)
        draw.line((left+6, 50, left+10, 53), CREAM, 2)


def _gavel(draw):
    draw.line((26, 26, 64, 65), BROWN, 13)
    draw.line((25, 24, 64, 63), HIDE, 10)
    draw.line((27, 22, 66, 61), TAN, 3)
    draw.ellipse((56, 55, 72, 71), LEATHER)
    draw.ellipse((58, 55, 70, 66), HIDE)
    draw.line((50, 61, 61, 50), GOLD, 4)
    _plate(draw, (8, 9, 50, 37), BROWN, 3)
    _plate(draw, (10, 9, 48, 32), HIDE, 3)
    draw.rectangle((11, 13, 47, 16), TAN)
    draw.rectangle((11, 27, 47, 31), LEATHER)
    for left in (4, 45):
        _plate(draw, (left, 6, left+10, 39), BROWN)
        _plate(draw, (left, 6, left+8, 35), LEATHER)
        draw.rectangle((left+1, 10, left+7, 15), HIDE)
    for left in (16, 37):
        draw.rectangle((left, 9, left+5, 36), AMBER)
        draw.rectangle((left, 10, left+4, 29), GOLD)
        draw.rectangle((left, 13, left+4, 16), CREAM)
    _plate(draw, (23, 74, 69, 85), LEATHER, 4)
    draw.rectangle((27, 74, 65, 76), TAN)
    _plate(draw, (18, 80, 74, 89), BROWN, 3)
    _plate(draw, (18, 80, 74, 84), HIDE)


def _padlock(draw):
    for inset, width, color in [(0, 12, SHADE), (1, 8, SILVER), (2, 3, CHROME)]:
        draw.arc((13+inset, inset, 58-inset, 45-inset), 180, 360, color, width)
        for left in (13+inset, 59-inset-width):
            draw.rectangle((left, 22, left+width-1, 39), color)
    _plate(draw, (6, 35, 65, 83), COPPER, 5)
    _plate(draw, (6, 35, 65, 80), AMBER, 5)
    _plate(draw, (6, 35, 62, 76), GOLD, 5)
    draw.line([(8, 53), (8, 41), (12, 37), (48, 37)], CREAM, 3)
    for offset, color in [(2, CREAM), (0, INK)]:
        draw.ellipse((27, 46+offset, 43, 62+offset), color)
        draw.polygon([(33, 57+offset), (37, 57+offset), (40, 69+offset), (30, 69+offset)], color)


def _bug(draw):
    for side in (-1, 1):
        tip = 37 + side*16
        draw.line((37+side*7, 12, tip, 3), SHADE, 4)
        draw.ellipse((tip-3, 0, tip+3, 6), SILVER)
        for y, bend in [(30, -10), (41, 0), (52, 10)]:
            draw.line([(37+side*16, y), (37+side*26, y), (37+side*32, y+bend)], SHADE, 5)
            draw.line((37+side*25, y-1, 37+side*31, y+bend-1), SILVER, 2)
    draw.ellipse((22, 7, 52, 32), NAVY)
    draw.arc((25, 9, 50, 30), 202, 273, SHADE, width=3)
    for left in (29, 41):
        draw.rectangle((left, 15, left+4, 19), WHITE)
    draw.ellipse((14, 22, 60, 68), RUBY)
    draw.ellipse((14, 22, 58, 64), RED)
    draw.arc((18, 25, 54, 61), 180, 255, CORAL, width=4)
    draw.rectangle((35, 22, 39, 68), RUBY)
    for left, top in [(24, 33), (42, 49)]:
        draw.ellipse((left, top, left+8, top+8), INK)


def _shield(draw):
    for inset, color in [(0, STEEL), (2, CHROME), (6, NAVY), (8, BLUE)]:
        draw.polygon([(34, inset), (68-inset, 7+inset), (68-inset, 39),
                      (62-inset, 53), (34, 77-inset), (6+inset, 53), (inset, 39),
                      (inset, 7+inset)], color)
    draw.polygon([(34, 8), (60, 15), (60, 39), (54, 53), (34, 69)], COBALT)
    draw.line((12, 33, 12, 18), CYAN, 3)
    for offset, color in [(3, NAVY), (0, WHITE)]:
        draw.line([(18, 35+offset), (29, 46+offset), (51, 23+offset)], color, 8, joint="curve")


def _target(draw):
    draw.ellipse((0, 6, 77, 83), RUBY)
    for inset, color in [(0, RED), (8, WHITE), (16, RED), (24, WHITE), (30, RED)]:
        draw.ellipse((inset, 6+inset, 74-inset, 80-inset), color)
    draw.arc((3, 9, 71, 77), 185, 261, CORAL, 3)
    draw.ellipse((33, 39, 41, 47), BROWN)
    draw.line((38, 42, 75, 5), BROWN, 7)
    draw.line((38, 41, 74, 5), TAN, 3)
    draw.polygon([(59, 20), (59, 11), (70, 0), (79, 0), (79, 7), (86, 7), (73, 20)], AMBER)
    draw.polygon([(59, 18), (59, 11), (70, 0), (77, 0)], GOLD)
    draw.polygon([(63, 18), (73, 18), (84, 7), (74, 7)], GOLD)
    draw.line((59, 19, 77, 1), CREAM, 2)


def _check(draw):
    points = [(0, 22), (9, 13), (20, 24), (43, 0), (53, 10), (21, 43), (19, 43)]
    for offset, color in [(offset, PINE) for offset in range(4, 0, -1)] + [(0, MINT)]:
        draw.polygon([(x, y+offset) for x, y in points], color)
    draw.line([(2, 22), (9, 15), (20, 26), (43, 2)], LIME, 3)
    draw.line((27, 19, 37, 9), WHITE)


def _cross(draw):
    for offset, color in [(offset, RUBY) for offset in range(4, 0, -1)] + [(0, RED)]:
        for start, end in [(5, 42), (42, 5)]:
            draw.line((start, 5+offset, end, 41+offset), color, 15)
    draw.line([(2, 9), (9, 2), (24, 17), (39, 2)], CORAL, 3)
    draw.line((29, 12, 36, 5), WHITE)


def _link(draw):
    for left, top, dark, mid, light in [(0, 21, SHADE, SILVER, CHROME), (33, 0, COBALT, BLUE, CYAN)]:
        for offset, color in [(0, dark), (2, mid)]:
            draw.rounded_rectangle((left, top, left+53, top+32-offset), 16-offset, color)
        draw.rounded_rectangle((left+9, top+8, left+44, top+23), 8, dark)
        draw.rounded_rectangle((left+9, top+10, left+44, top+23), 7, CLEAR)
        draw.arc((left+2, top+2, left+29, top+28), 183, 270, light, 3)
        draw.line((left+15, top+3, left+27, top+3), light, 3)
    # Weave the silver link over the near side of the blue ring.
    draw.arc((22, 21, 53, 53), 264, 355, SILVER, 9)
    draw.arc((24, 23, 51, 51), 264, 321, CHROME, 2)
    draw.arc((33, 0, 65, 32), 92, 165, COBALT, 10)
    draw.arc((33, 0, 65, 30), 92, 165, BLUE, 8)


def _building(draw):
    draw.polygon([(46, 0), (92, 21), (0, 21)], CHROME)
    draw.polygon([(46, 4), (79, 20), (13, 20)], STEEL)
    _stud(draw, 46, 13)
    draw.rectangle((0, 21, 92, 24), SILVER)
    draw.rectangle((3, 25, 89, 32), CHROME)
    draw.rectangle((3, 30, 89, 32), STEEL)
    draw.rectangle((9, 33, 83, 68), INK)
    # Twelve pixels per shaft, nine per gap, and equal nine-pixel margins.
    for left in (9, 30, 51, 72):
        draw.rectangle((left, 33, left+11, 68), SILVER)
        draw.rectangle((left, 33, left+7, 68), CHROME)
        draw.rectangle((left+3, 39, left+4, 62), SILVER)
        for top in (33, 64):
            _plate(draw, (left-2, top, left+13, top+4), STEEL, 1)
            draw.rectangle((left-1, top, left+12, top+2), CHROME)
    for top, left in [(69, 3), (75, 0)]:
        draw.rectangle((left, top, 92-left, top+5), STEEL)
        draw.rectangle((left, top, 92-left, top+2), SILVER)


def _arrow_down(draw):
    _plate(draw, (18, 0, 41, 42), AMBER, 2)
    _plate(draw, (18, 0, 38, 41), GOLD, 2)
    draw.line([(21, 32), (21, 3), (34, 3)], CREAM, 3)
    draw.polygon([(0, 36), (59, 36), (59, 39), (31, 68), (28, 68), (0, 39)], AMBER)
    draw.polygon([(0, 36), (59, 36), (30, 66)], GOLD)
    draw.line((3, 37, 17, 37), CREAM, 2)
    draw.line((5, 39, 20, 54), CREAM, 2)


FINE_SIGNS = {
    "scales": _scales, "gavel": _gavel, "padlock": _padlock, "bug": _bug,
    "shield": _shield, "target": _target, "check": _check, "cross": _cross,
    "link": _link, "building": _building, "arrow_down": _arrow_down,
}
