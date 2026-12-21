"""Kitchen and week sprites on the kinetic three-subpixel grid, before the common outer contour."""
from functools import partial

from PIL import Image, ImageDraw, ImageFilter

from pixel_assets import (PIXEL_INK as INK, PIXEL_WHITE as WHITE, PIXEL_YELLOW as GOLD,
                          PIXEL_YELLOW_LIGHT as CREAM, PIXEL_RED as RED, PIXEL_WOOD as WOOD,
                          PIXEL_WOOD_DARK as LEATHER)

ICE = "#dcf2ff"
PORCELAIN = "#d6dae4"
SILVER = "#b2bac8"
STEEL = "#76829e"
SHADE = "#485575"
GLASS = "#343a4c"
CHROME = "#99cef7"
BLUE = "#4682e6"
SKY = "#78acfa"
COBALT = "#2850aa"
LINING = "#24305c"
AMBER = "#dea01e"
TAN = "#dc9752"
RUBY = "#961422"
CORAL = "#ffa0a0"
ORANGE = "#ff8018"
RUSSET = "#c45c14"
GREEN = "#3cbe5a"
PINE = "#1e823c"
LIME = "#94e973"


def _feet(draw, width, bottom):
    for left in (4, width - 14):
        draw.rounded_rectangle((left, bottom - 9, left + 9, bottom), 2, SHADE)
        draw.rectangle((left + 1, bottom - 4, left + 7, bottom - 3), STEEL)


def _fridge(draw):
    _feet(draw, 66, 95)
    draw.rectangle((2, 24, 63, 36), SHADE)
    for top, bottom in ((0, 29), (33, 89)):
        draw.rounded_rectangle((0, top, 65, bottom), 6, STEEL)
        draw.rounded_rectangle((0, top, 64, bottom - 2), 5, SILVER)
        draw.rounded_rectangle((0, top, 58, bottom - 2), 5, PORCELAIN)
        draw.rounded_rectangle((1, top + 1, 54, bottom - 5), 4, WHITE)
        draw.rounded_rectangle((6, top + 5, 13, top + 24), 2, SILVER)
        draw.rounded_rectangle((5, top + 4, 11, top + 22), 2, SHADE)
        draw.rectangle((6, top + 5, 8, top + 20), STEEL)
        draw.line((6, top + 6, 6, top + 15), ICE)
    draw.rounded_rectangle((38, 6, 50, 10), 2, STEEL)
    draw.line((40, 7, 47, 7), ICE)
    draw.polygon([(29, 44), (49, 40), (53, 59), (33, 63)], SILVER)
    draw.polygon([(28, 42), (48, 38), (51, 55), (47, 59), (32, 61)], GOLD)
    draw.polygon([(46, 54), (51, 55), (47, 59)], CREAM)
    for y, end in ((49, 45), (53, 41)):
        draw.line((34, y, end, y - 2), WOOD, 2)
    draw.ellipse((34, 36, 42, 44), RUBY)
    draw.ellipse((34, 36, 41, 42), RED)
    draw.rectangle((36, 37, 38, 38), CORAL)


def _stove(draw):
    _feet(draw, 84, 89)
    for x in (21, 62):
        draw.polygon([(x-11, 17), (x-9, 6), (x-5, 10), (x, 0), (x+5, 9), (x+8, 5),
                      (x+11, 14), (x+9, 18), (x-9, 18)], ORANGE)
        draw.polygon([(x-7, 17), (x, 6), (x+2, 12), (x+5, 10), (x+7, 17)], GOLD)
        draw.polygon([(x-3, 17), (x, 12), (x+3, 17)], CREAM)
        draw.rectangle((x-14, 18, x+14, 20), INK)
    draw.rounded_rectangle((0, 21, 83, 83), 4, STEEL)
    draw.rounded_rectangle((0, 21, 79, 80), 3, SILVER)
    draw.rectangle((0, 22, 82, 35), PORCELAIN)
    draw.line((1, 22, 81, 22), WHITE, 2)
    draw.line((0, 36, 83, 36), SHADE, 2)
    for x in (10, 24, 59, 73):
        draw.ellipse((x-4, 25, x+4, 34), STEEL)
        draw.ellipse((x-4, 24, x+4, 32), GLASS)
        draw.line((x, 25, x, 28), WHITE, 2)
    draw.rounded_rectangle((34, 25, 49, 32), 1, INK)
    for x in (37, 42, 45):
        draw.rectangle((x, 28, x+1, 29), LIME)
    draw.rounded_rectangle((7, 40, 75, 46), 2, SHADE)
    draw.rounded_rectangle((7, 39, 74, 43), 2, WHITE)
    draw.rounded_rectangle((7, 49, 75, 76), 4, INK)
    draw.rounded_rectangle((10, 52, 72, 73), 2, GLASS)
    for y in (64, 69):
        draw.line((12, y, 70, y), STEEL, 2)
    for x, width in ((12, 6), (23, 2), (47, 3)):
        draw.polygon([(x, 72), (x+17, 53), (x+17+width, 53), (x+width, 72)], CHROME)


def _knives(draw):
    draw.rounded_rectangle((0, 26, 83, 35), 2, GLASS)
    draw.rectangle((1, 27, 82, 31), STEEL)
    for x in (3, 80):
        draw.ellipse((x-1, 29, x+1, 31), ICE)
    for left, right, tip, handle in ((7, 25, 89, WOOD), (35, 48, 89, RED), (63, 74, 66, LEATHER)):
        draw.rounded_rectangle((left, 0, left+10, 31), 3, GLASS)
        draw.rounded_rectangle((left+1, 0, left+8, 27), 2, handle)
        draw.line((left+2, 3, left+2, 24), CORAL if handle == RED else TAN)
        for y in (6, 21):
            draw.ellipse((left+4, y-1, left+6, y+1), ICE)
        draw.rectangle((left, 27, right, 31), SHADE)
        draw.line((left+1, 28, right-1, 28), WHITE)
        draw.polygon([(left, 32), (right, 32), (right, tip-16), (right-4, tip-8), (left, tip)], ICE)
        draw.polygon([(left, 32), (right-4, 32), (right-4, tip-15), (left, tip-2)], SILVER)
        draw.line((left, 32, left, tip), STEEL, 2)
        draw.polygon([(left+2, 49), (right-3, 38), (right-3, 44), (left+2, 55)], WHITE)
        if handle == RED:
            for y in range(38, tip-15, 5):
                draw.polygon([(right, y-2), (right-3, y), (right, y+1)], (0, 0, 0, 0))


def _counter(draw):
    draw.rounded_rectangle((21, 3, 62, 43), 2, STEEL)
    draw.rectangle((21, 3, 60, 40), WHITE)
    for x in range(24, 60, 6):
        draw.rounded_rectangle((x, 0, x+2, 7), 1, SHADE)
        draw.point((x+1, 1), ICE)
    for y, end in ((13, 55), (23, 51), (33, 56)):
        draw.line([(24, y), (28, y+4), (34, y-3)], PINE, 3)
        draw.rectangle((38, y, end, y+2), STEEL)
    draw.rectangle((66, 36, 86, 41), GOLD)
    draw.line((67, 40, 86, 40), AMBER, 2)
    draw.rectangle((66, 36, 71, 41), CORAL)
    draw.rectangle((71, 36, 73, 41), STEEL)
    draw.polygon([(87, 36), (93, 39), (87, 41)], TAN)
    draw.rectangle((92, 38, 94, 40), INK)
    draw.rectangle((3, 51, 92, 77), STEEL)
    for x in (3, 49):
        draw.rectangle((x, 52, x+43, 75), PORCELAIN)
        draw.rectangle((x+3, 55, x+40, 73), WHITE)
        draw.rectangle((x+6, 58, x+37, 71), PORCELAIN)
        draw.rectangle((x+7, 59, x+37, 71), ICE)
    for x in (40, 55):
        draw.ellipse((x-3, 57, x+3, 64), SHADE)
        draw.ellipse((x-3, 56, x+2, 61), STEEL)
        draw.line((x-1, 57, x+1, 57), WHITE)
    draw.rounded_rectangle((0, 42, 95, 52), 2, LEATHER)
    draw.rectangle((0, 43, 95, 49), WOOD)
    draw.rectangle((0, 42, 95, 46), TAN)
    for x in (4, 38, 75):
        draw.line((x, 45, x+12, 45), WOOD)
        draw.line((x+6, 48, x+17, 48), TAN)


def _recipe(draw):
    draw.polygon([(0, 2), (71, 2), (71, 75), (57, 89), (0, 89)], PORCELAIN)
    draw.polygon([(0, 2), (68, 2), (68, 74), (56, 86), (0, 86)], WHITE)
    draw.polygon([(56, 89), (56, 74), (71, 74)], SILVER)
    draw.polygon([(57, 85), (57, 74), (68, 74)], ICE)
    draw.rounded_rectangle((0, 0, 71, 28), 3, RUBY)
    draw.rounded_rectangle((0, 0, 70, 25), 3, RED)
    draw.rounded_rectangle((23, 13, 48, 22), 3, WHITE)
    draw.rectangle((19, 13, 52, 15), WHITE)
    draw.polygon([(20, 10), (26, 6), (45, 6), (51, 10)], WHITE)
    draw.rectangle((32, 3, 39, 7), WHITE)
    draw.rectangle((7, 34, 53, 39), GLASS)
    for y, color, end in ((49, RED, 62), (61, ORANGE, 55), (73, GREEN, 48)):
        draw.ellipse((7, y-4, 14, y+3), color)
        draw.rectangle((20, y-2, end, y+1), STEEL)


def _chef_hat(draw):
    for left, top in ((0, 15), (40, 15), (18, 0)):
        draw.ellipse((left, top, left+37, top+36), SILVER)
        draw.ellipse((left, top, left+35, top+34), PORCELAIN)
        draw.ellipse((left+1, top, left+31, top+30), WHITE)
    draw.polygon([(8, 34), (65, 30), (69, 46), (65, 58), (13, 58)], PORCELAIN)
    draw.polygon([(6, 33), (61, 28), (57, 52), (14, 52)], WHITE)
    for x, shift in ((13, 5), (24, 3), (36, 0), (49, -3), (61, -5)):
        draw.polygon([(x, 29), (x+shift, 53), (x+shift+4, 53)], PORCELAIN)
    draw.rounded_rectangle((12, 56, 65, 77), 3, SILVER)
    draw.rectangle((13, 59, 62, 75), PORCELAIN)
    draw.rectangle((13, 59, 56, 74), WHITE)
    for x in (23, 35, 47):
        draw.rectangle((x, 59, x+2, 74), PORCELAIN)


def _plate(draw):
    draw.ellipse((0, 36, 95, 71), SILVER)
    draw.ellipse((0, 34, 95, 67), WHITE)
    draw.ellipse((6, 38, 89, 64), CHROME)
    draw.ellipse((8, 39, 87, 62), WHITE)
    draw.ellipse((13, 41, 82, 60), PORCELAIN)
    draw.ellipse((19, 30, 76, 58), AMBER)
    for x, y in ((28, 40), (43, 36), (56, 42), (22, 45), (35, 46), (51, 48)):
        draw.ellipse((x, y-8, x+19, y+7), GOLD, CREAM, 3)
        draw.arc((x+3, y-4, x+17, y+6), 175, 335, AMBER, 2)
    for x, y in ((31, 30), (41, 26), (49, 31), (38, 34)):
        draw.ellipse((x, y, x+14, y+9), RUBY)
        draw.ellipse((x, y-1, x+14, y+7), RED)
    draw.line((34, 32, 39, 31), CORAL, 2)
    draw.polygon([(46, 32), (35, 26), (34, 20), (43, 21)], GREEN)
    draw.polygon([(46, 32), (48, 22), (58, 19), (55, 27)], PINE)
    draw.line((46, 31, 54, 24), LIME, 2)
    draw.polygon([(71, 15), (89, 0), (94, 0), (95, 5), (74, 20)], STEEL)
    draw.line((76, 13, 92, 1), ICE, 3)
    draw.ellipse((60, 10, 82, 26), STEEL)
    draw.ellipse((60, 9, 81, 23), ICE)
    draw.ellipse((63, 11, 79, 21), SILVER)
    draw.ellipse((64, 14, 76, 21), RED)
    draw.line((67, 16, 71, 16), CORAL, 2)


def _ingredients(draw):
    for tip in ((2, 2), (0, 15), (5, 27)):
        x, y = tip
        draw.polygon([(21, 16), (x+6, max(0, y-5)), tip, (x+3, y+3)], PINE)
        draw.line((x+2, y, 18, 14), GREEN, 3)
    draw.polygon([(16, 11), (22, 5), (78, 13), (84, 16), (23, 26), (17, 22)], RUSSET)
    draw.polygon([(16, 11), (22, 5), (78, 13), (82, 16), (21, 22), (16, 19)], ORANGE)
    draw.line((21, 9, 54, 12), GOLD, 2)
    for x, y in ((29, 7), (38, 16), (47, 10), (60, 15)):
        draw.line((x, y, x-2, y+4), RUSSET, 2)
    draw.ellipse((3, 31, 47, 71), RUBY)
    draw.ellipse((3, 31, 44, 66), RED)
    draw.arc((8, 37, 39, 63), 187, 234, CORAL, 4)
    draw.ellipse((10, 51, 12, 53), CORAL)
    draw.polygon([(10, 35), (23, 30), (37, 33), (29, 35), (33, 41), (24, 37), (16, 41), (19, 35)], PINE)
    draw.line([(25, 34), (26, 29), (32, 28)], GREEN, 4)
    draw.polygon([(56, 54), (60, 40), (67, 30), (72, 27), (78, 27), (84, 32),
                  (89, 42), (92, 54)], "#deccac")
    draw.ellipse((56, 39, 92, 71), "#deccac")
    draw.ellipse((58, 28, 86, 66), "#f6ead2")
    draw.ellipse((63, 36, 70, 46), WHITE)


def _kitchen(draw):
    """Fit the same artwork to a tiled wall, with a one-pixel separator around the inset pieces."""
    draw.rectangle((0, 0, 143, 86), "#b0d6ce")
    for start in range(0, 144, 12):
        draw.line((start, 0, start, 86), "#96c0b8")
        if start < 86:
            draw.line((0, start, 143, start), "#96c0b8")
            draw.line((0, start+1, 143, start+1), "#c7e4da")
    draw.rectangle((0, 87, 143, 95), WOOD)
    draw.line((0, 87, 143, 87), LEATHER, 2)
    for x in range(12, 144, 24):
        draw.line((x, 89, x, 95), LEATHER)
        draw.line((x+3, 91, x+11, 91), TAN)

    for paint, size, target, left, top in (
        (_fridge, (66, 96), (34, 78), 3, 9),
        (_counter, (96, 78), (58, 71), 42, 16),
        (_stove, (84, 90), (36, 45), 105, 42),
        (_knives, (84, 90), (36, 33), 105, 3),
        (_recipe, (72, 90), (18, 29), 83, 8),
    ):
        sprite = Image.new("RGBA", size)
        paint(ImageDraw.Draw(sprite))
        sprite = sprite.resize(target, Image.Resampling.NEAREST)
        border = Image.new("L", (target[0]+2, target[1]+2))
        border.paste(sprite.getchannel("A"), (1, 1))
        draw.bitmap((left-1, top-1), border.filter(ImageFilter.MaxFilter(3)), INK)
        for y in range(target[1]):
            for x in range(target[0]):
                color = sprite.getpixel((x, y))
                if color[3]:
                    draw.point((left+x, top+y), color)
    draw.ellipse((89, 5, 94, 10), GOLD)


# Three subpixels per original cell. The bases and all folder positions must match the transition anchors.
BASE_TOP = 87
LID_HEIGHT = 24
FAT = 24
THIN = 12
CLIENT = 18
STRAPS = (24, 105)


def _folder(draw, width, left=0, top=0, bottom=77):
    right = left + width - 1
    if width >= FAT:
        draw.rectangle((left, top, right, bottom), AMBER)
        draw.rectangle((left, top, left+4, bottom-1), GOLD)
        draw.rectangle((right-4, top, right-2, bottom-1), GOLD)
        draw.rectangle((left+5, top+1, right-5, bottom), WHITE)
        for x in range(left+7, right-5, 4):
            draw.line((x, top+2+(x-left)%3, x, bottom), SILVER)
        draw.rectangle((left+1, top, left+3, top+5), CREAM)
        draw.line((right, top+2, right, bottom), WOOD)
        return
    client = width == CLIENT
    draw.rounded_rectangle((left, top, right, bottom), 2, PINE if client else AMBER)
    draw.rectangle((left, top+2, right-2, bottom-1), GREEN if client else GOLD)
    draw.rectangle((left+1, top+1, right-3, top+7), WHITE if client else CREAM)
    draw.line((left+1, top+8, left+1, bottom-3), LIME if client else CREAM)
    if client:
        draw.rectangle((left+6, top+14, left+9, top+25), WHITE)
        draw.rectangle((left+2, top+18, right-3, top+21), WHITE)
    else:
        draw.rectangle((left+2, top+13, right-4, top+14), AMBER)
        draw.rectangle((left+2, top+17, right-4, top+18), AMBER)


def _straps(draw, top, bottom):
    for x in STRAPS:
        draw.rectangle((x, top, x+8, bottom), LEATHER)
        draw.rectangle((x+1, top, x+6, bottom-1), WOOD)
        draw.line((x+1, top+1, x+1, bottom-2), TAN)
        for y in range(top+3, bottom-2, 5):
            draw.line((x+5, y, x+5, y+1), TAN)


def _base(draw):
    draw.rounded_rectangle((0, BASE_TOP, 137, 131), 8, COBALT)
    draw.rectangle((0, BASE_TOP, 137, 105), BLUE)
    draw.rounded_rectangle((1, BASE_TOP, 133, 126), 6, BLUE)
    draw.rectangle((0, BASE_TOP, 137, 91), SKY)
    draw.line((0, 92, 137, 92), COBALT)
    draw.line((5, 88, 131, 88), ICE)
    for x in (3, 119):
        draw.rounded_rectangle((x, 115, x+14, 128), 4, COBALT)
        draw.ellipse((x+5, 120, x+8, 123), SKY)
    _straps(draw, BASE_TOP, 131)
    for x in STRAPS:
        draw.rounded_rectangle((x-2, 98, x+10, 109), 2, LEATHER)
        draw.rounded_rectangle((x-2, 97, x+10, 107), 2, GOLD)
        draw.line((x, 98, x+8, 98), CREAM)
        draw.rectangle((x+1, 100, x+7, 104), WOOD)
        draw.rectangle((x+3, 102, x+5, 106), GOLD)
    for x in (54, 75):
        draw.rounded_rectangle((x, 104, x+8, 115), 2, SHADE)
        draw.rounded_rectangle((x, 103, x+7, 113), 2, SILVER)
        draw.line((x+1, 104, x+6, 104), WHITE)
    draw.line([(58, 110), (58, 104), (61, 101), (76, 101), (79, 104), (79, 110)], INK, 6, joint="curve")
    draw.line((61, 100, 76, 100), STEEL, 2)


def _case(draw, *, lid_top=None, width=None, client=False):
    """Open states show the lining. A lowered lid always rests on the exposed papers or the base."""
    if lid_top is None:
        draw.rounded_rectangle((0, 12, 137, BASE_TOP), 8, SKY)
        draw.rounded_rectangle((0, 16, 137, BASE_TOP), 7, BLUE)
        draw.rounded_rectangle((6, 20, 131, BASE_TOP), 5, COBALT)
        draw.rounded_rectangle((9, 24, 128, BASE_TOP), 4, LINING)
        draw.line((13, 28, 124, 28), SHADE, 2)
        for x in range(14, 125, 5):
            draw.line((x, 31, x+1, 31), STEEL)
        draw.rectangle((9, 77, 128, BASE_TOP-1), INK)
        folder_top = 42
    else:
        folder_top = lid_top + LID_HEIGHT
        draw.rounded_rectangle((0, lid_top, 137, folder_top-1), 7, SKY)
        draw.rounded_rectangle((0, lid_top+4, 137, folder_top-1), 5, BLUE)
        draw.rectangle((0, folder_top-6, 137, folder_top-1), COBALT)
        draw.line((7, lid_top+1, 129, lid_top+1), ICE)
        _straps(draw, lid_top, folder_top-1)
    if width:
        for index in range(5):
            _folder(draw, width, 9 + index * width, folder_top, BASE_TOP-1)
        if client:
            _folder(draw, CLIENT, 75, folder_top, BASE_TOP-1)
    _base(draw)


FINE_SCENES = {
    "fridge": _fridge,
    "stove": _stove,
    "knives": _knives,
    "counter": _counter,
    "recipe": _recipe,
    "chef_hat": _chef_hat,
    "plate": _plate,
    "ingredients": _ingredients,
    "kitchen": _kitchen,
    "suitcase_empty": _case,
    "suitcase_full": partial(_case, lid_top=18, width=FAT),
    "suitcase_squeezed": partial(_case, lid_top=42, width=FAT),
    "suitcase_room": partial(_case, width=THIN),
    "suitcase_new_client": partial(_case, width=THIN, client=True),
    "suitcase_closed": partial(_case, lid_top=BASE_TOP-LID_HEIGHT),
    "folder_fat": partial(_folder, width=36),
    "folder_thin": partial(_folder, width=THIN),
    "folder_client": partial(_folder, width=CLIENT),
}
