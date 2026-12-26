"""Kinetic pixel props. Motion uses logical cells, while the artists paint finer native dots."""
from dataclasses import dataclass
from functools import lru_cache
from math import cos, radians, sin

from PIL import Image, ImageDraw, ImageFilter

from fine_documents import FINE_DOCUMENTS, GREEN, PIXEL_GLYPHS, review_page, robot_conversation
from fine_icons import FINE_ICONS
from fine_scenes import BASE_TOP, FAT, FINE_SCENES, THIN
from fine_signs import FINE_SIGNS
from pixel_assets import PIXEL_INK, _with_hard_shadow
from pixel_detail import DETAIL, display_size

MARGIN_CELLS = 2
STEEL = (178, 186, 200, 255)
STEEL_DARK = (118, 126, 142, 255)
CHAT_BLUE = (225, 236, 255, 255)
GREEN_DARK = (30, 130, 60, 255)
FLAME_ORANGE = (255, 128, 24, 255)
BUILDING_COLUMNS = 4
SUITCASE_CELLS = (46, 44)
SUITCASE_BASE_TOP = BASE_TOP // DETAIL
SUITCASE_INSIDE = (3, 42)
SUITCASE_FOLDERS = 5
SUITCASE_FAT_WIDTH = FAT // DETAIL
SUITCASE_THIN_WIDTH = THIN // DETAIL


def suitcase_folder_lefts(folder_width):
    """Return the left edges of the folders in the coordinate system used by existing plans."""
    return [SUITCASE_INSIDE[0] + index * folder_width for index in range(SUITCASE_FOLDERS)]


@dataclass(frozen=True)
class PropDrawing:
    """The logical footprint and its painting function. All drawing coordinates are native dots."""
    cells: tuple
    draw: object

    @property
    def native_size(self):
        return tuple(length * DETAIL for length in self.cells)


FOOTPRINTS = {
    "wallet": (32, 27), "wallet_cash": (32, 27), "client": (42, 23),
    "queue": (42, 23), "processor": (29, 28), "processor_active": (29, 28),
    "worried": (27, 26), "relieved": (27, 26), "contract": (22, 30),
    "contract_blank": (22, 30), "scales": (32, 29), "gavel": (26, 30),
    "padlock": (24, 28), "magnifier": (27, 27), "chat_short": (28, 14),
    "chat": (28, 20), "chat_long": (28, 29), "warning": (27, 24),
    "bug": (25, 23), "gear": (25, 25), "book": (23, 26),
    "checklist": (23, 30), "shield": (23, 26), "briefcase": (28, 22),
    "folder": (30, 24), "target": (29, 28), "report": (22, 30),
    "report_checked": (22, 30), "check": (18, 16), "cross": (16, 17),
    "link": (29, 18), "building": (31, 27), "fridge": (22, 32),
    "stove": (28, 30), "knives": (28, 30), "counter": (32, 26),
    "recipe": (24, 30), "chef_hat": (26, 26), "plate": (32, 24),
    "ingredients": (31, 24), "kitchen": (48, 32), "suitcase_empty": (46, 44),
    "suitcase_full": (46, 44), "suitcase_squeezed": (46, 44), "suitcase_room": (46, 44),
    "suitcase_new_client": (46, 44), "suitcase_closed": (46, 44), "agenda": (24, 30),
    "alarm_clock": (28, 31), "phone_unread": (24, 34), "folder_fat": (12, 26),
    "folder_thin": (4, 26), "folder_client": (6, 26), "hours_table": (31, 29),
    "traffic_ticket": (20, 30), "pdf_file": (22, 30), "pdf_ready": (22, 30),
    "arrow_down": (20, 23), "review_page": (22, 30), "tasks_open": (36, 30),
    "tasks_first": (36, 30), "tasks_next": (36, 30), "tasks_done": (36, 30),
    "robot_head": (43, 32), "robot_reply": (43, 32), "dialogue": (34, 27),
    "dialogue_reply": (34, 27), "tasks_pending": (23, 30),
}
PAINTERS = FINE_ICONS | FINE_SIGNS | FINE_SCENES | FINE_DOCUMENTS
PROPS = {name: PropDrawing(cells, PAINTERS[name]) for name, cells in FOOTPRINTS.items()}


def outline_cells(small, width=1):
    """An opaque contour follows all exterior and interior edges without smoothing the palette."""
    mask = small.getchannel("A").filter(ImageFilter.MaxFilter(2 * width + 1))
    outline = Image.new("RGBA", small.size, PIXEL_INK)
    outline.putalpha(mask)
    outline.alpha_composite(small)
    return outline


def _finish(layer):
    margin = MARGIN_CELLS * DETAIL
    canvas = Image.new("RGBA", (layer.width + 2 * margin, layer.height + 2 * margin))
    canvas.alpha_composite(layer, (margin, margin))
    return _with_hard_shadow(outline_cells(canvas, DETAIL), DETAIL)


GEAR_ANGLE_STEPS = 16   # posiciones distintas por vuelta de un diente: alcanza para que gire parejo


def gear_angle_step(angle_deg, teeth):
    """El ángulo redondeado a uno de los GEAR_ANGLE_STEPS pasos entre diente y diente (para cachear los dibujos)."""
    step = 360 / teeth / GEAR_ANGLE_STEPS
    return round(angle_deg / step) % (GEAR_ANGLE_STEPS * teeth) * step


@lru_cache(maxsize=128)
def make_gear(angle_deg, pixel_size, radius_cells=10, teeth=8, color=STEEL, hub_color=STEEL_DARK):
    """Rotate the entire tooth profile, keeping its hub and shadow fixed in logical space."""
    size = (2 * (radius_cells + 3) + 1) * DETAIL
    layer = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(layer)
    center = size // 2
    radius = radius_cells * DETAIL
    points = []
    for index in range(teeth):
        for offset, distance in ((-.28, radius-1), (-.17, radius+8), (.17, radius+8), (.28, radius-1)):
            angle = radians(angle_deg + 360 * (index + offset) / teeth)
            points.append((center+round(cos(angle)*distance), center+round(sin(angle)*distance)))
    draw.polygon(points, color)
    hub = max(2 * DETAIL, radius // 2)
    for length, fill in ((hub + 2, PIXEL_INK), (hub, hub_color), (DETAIL + 2, (0, 0, 0, 0))):
        draw.ellipse((center-length, center-length, center+length, center+length), fill)
    return display_size(_finish(layer), pixel_size)


@lru_cache(maxsize=128)
def native_prop(name):
    """Cache only the small native sprite. Shots at different zoom levels reuse the same ink."""
    if name not in PROPS:
        raise ValueError(f"pixel_props.make_prop: no conozco «{name}». Los que hay son {sorted(PROPS)}")
    drawing = PROPS[name]
    layer = Image.new("RGBA", drawing.native_size)
    drawing.draw(ImageDraw.Draw(layer))
    return _finish(layer)


@lru_cache(maxsize=128)
def make_prop(name, pixel_size):
    """Use the scale requested by the plan without changing its object's bounding box."""
    return display_size(native_prop(name), pixel_size)


@lru_cache(maxsize=48)
def verification_step(step, steps):
    """One native frame of the check being written on the paper."""
    layer = Image.new("RGBA", PROPS["review_page"].native_size)
    review_page(ImageDraw.Draw(layer), step / steps)
    return _finish(layer)


@lru_cache(maxsize=48)
def reply_step(step, steps):
    """Render the gaze and the typing beats on the same grid as the resting head."""
    layer = Image.new("RGBA", PROPS["robot_head"].native_size)
    robot_conversation(ImageDraw.Draw(layer), step / steps)
    return _finish(layer)
