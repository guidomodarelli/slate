"""Objetos pixel animados que ilustran lo que se dice (regla de Guido del 2026-11-27): un objeto que aparece y flota
(PixelProp), uno que cambia de dibujo en cada palabra (PixelPropSequence: el chat que se alarga), engranajes que
giran (SpinningGears) y un globo de chat con un pedido que se escribe mientras se dice (PromptBubble).

Se comportan como los demás gráficos (overlays.Overlay): van adelante, crecen de a píxeles enteros con un resorte y
la zona segura los corre con translate. Los dibujos están en pixel_props.py.

Los objetos, la secuencia y los engranajes van al costado de la cara: si la tapan, el render los corre hacia el
costado del área segura antes de dibujar y, si la cara se mueve, los mueve con ella (face_avoidance.py y
overlays.FaceShift; pedido de Guido del 27/11/2026). avoid_face=False deja
uno donde lo puso el plan (por ejemplo, una marca pegada a una palabra del título). El globo de chat no se corre: es un
texto ancho que va abajo.

Movimiento (M23): lo que se desliza (move_to) lo hace con un resorte (motion.spring_path), siempre de a píxeles enteros
del dibujo. Continuidad (M26): la secuencia puede transformar un dibujo en el siguiente celda por celda
(morph_seconds, pixel_morph.py) en vez de cambiarlo de golpe.
"""
import math

from PIL import Image, ImageDraw

from constants import FONT_GROTESK, INK
from motion import paste_rgba, spring_path
from overlays import Overlay, POP_SECONDS
from pixel_props import CHAT_BLUE, MARGIN_CELLS, outline_cells, gear_angle_step, make_gear, make_prop
from pixel_assets import _with_hard_shadow
from pixel_detail import DETAIL, display_size
from pixel_morph import Drawing, morph_frame, reference_size
from typography import load_font

PROP_BOB_PX = 8
PROP_BOB_PERIOD_SECONDS = 1.3
SWAP_BOUNCE_SECONDS = 0.18
GEAR_TURNS_PER_SECOND = 0.35
SMALL_GEAR_RATIO = 0.6
BUBBLE_PADDING_PX = 34
BUBBLE_LINE_GAP = 1.18
BUBBLE_TAIL_CELLS = 4


def _snap(value, pixel_size):
    return round(value / pixel_size) * pixel_size


def _bob(time, start, pixel_size):
    """Flota arriba y abajo en pasos de píxel entero (no se deforma)."""
    return _snap(PROP_BOB_PX * math.sin(2 * math.pi * (time - start) / PROP_BOB_PERIOD_SECONDS), pixel_size)


class PixelProp(Overlay):
    """Un objeto pixel (una clave de pixel_props.PROPS) que aparece creciendo de a píxeles enteros con un resorte,
    flota y se va achicando. Con move_to va de center a move_to mientras está, con un resorte que se asienta al irse
    (por ejemplo, la lupa que recorre el contrato). Si tapa la cara, el render lo corre hacia el costado
    (avoid_face=False lo deja quieto)."""

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero (para la zona segura)."""
        self.center = (self.center[0] + delta_x, self.center[1] + delta_y)
        if self.move_to is not None:
            self.move_to = (self.move_to[0] + delta_x, self.move_to[1] + delta_y)

    def __init__(self, start, end, prop, center, pixel_size=6, move_to=None, bob=True, avoid_face=True):
        super().__init__(start, end)
        make_prop(prop, 1)   # falla enseguida, diciendo cuáles hay, si el objeto no existe
        self.prop, self.center, self.pixel_size, self.move_to, self.bob = prop, center, int(pixel_size), move_to, bob
        self.avoids_face = bool(avoid_face)
        self.layout_label = f"objeto pixel «{prop}»"

    def entrance_sprite(self):
        return make_prop(self.prop, self.pixel_size), POP_SECONDS

    def _position(self, time):
        if self.move_to is None:
            return self.center
        return spring_path(time, ((self.start, self.center), (self.end, self.move_to)))

    def _draw(self, canvas, time):
        size = round(self.pixel_size * self._presence(time))
        if size <= 0:
            return
        from kinetic_graphics import sprite_at
        drawing = image = make_prop(self.prop, size)
        entering = sprite_at(getattr(self, "motion_frames", {}), time)
        if entering is not None:
            image = entering.resize(tuple(max(1, round(side * size / self.pixel_size)) for side in entering.size),
                                    Image.Resampling.NEAREST)
        center_x, center_y = self._position(time)
        bob = _bob(time, self.start, size) if self.bob else 0
        # The grid follows the drawing, not the transparent cell of the entrance pose: it enters where it will rest.
        left, top = _snap(center_x - drawing.width / 2, size), _snap(center_y - drawing.height / 2, size) + bob
        paste_rgba(canvas, image, left - (image.width - drawing.width) / 2, top - (image.height - drawing.height) / 2)


class PixelPropSequence(Overlay):
    """Un lugar donde el objeto cambia de dibujo en cada momento de changes ([(momento, objeto), …]): el chat que se
    alarga «cada vez más», el informe que se llena de tildes. anchor dice qué borde queda fijo al cambiar de tamaño
    («top»: crece hacia abajo; «bottom»: hacia arriba; «center»). Si tapa la cara, el render lo corre hacia el costado
    (avoid_face=False lo deja quieto).

    morph_seconds: con 0 (lo de siempre) cambia de golpe, con un saltito; con más (pixel_morph.MORPH_SECONDS en los
    planes nuevos), cada cambio transforma el dibujo anterior en el nuevo celda por celda durante ese tiempo
    (pixel_morph.py), sin cortar."""

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero (para la zona segura)."""
        self.center = (self.center[0] + delta_x, self.center[1] + delta_y)

    def __init__(self, changes, end, center, pixel_size=6, anchor="center", avoid_face=True, morph_seconds=0.0):
        if not changes:
            raise ValueError("PixelPropSequence: hace falta al menos un objeto en changes")
        if anchor not in ("top", "bottom", "center"):
            raise ValueError(f"PixelPropSequence: anchor tiene que ser «top», «bottom» o «center», no «{anchor}»")
        changes = sorted(changes)
        super().__init__(changes[0][0], end)
        for _, prop in changes:
            make_prop(prop, 1)
        if morph_seconds < 0:
            raise ValueError(f"PixelPropSequence: morph_seconds no puede ser negativo ({morph_seconds})")
        self.changes, self.center, self.pixel_size, self.anchor = changes, center, int(pixel_size), anchor
        self.avoids_face = bool(avoid_face)
        self.morph_seconds = float(morph_seconds)
        self.layout_label = "objeto pixel que cambia: " + " → ".join(prop for _, prop in changes)

    def _current_index(self, time):
        return max((index for index, change in enumerate(self.changes) if change[0] <= time), default=0)

    def _current(self, time):
        return self.changes[self._current_index(time)]

    def _place(self, width, height, size):
        """(izquierda, arriba) de un dibujo de ese tamaño, con el borde de anchor fijo y en la grilla de su píxel."""
        top = {"top": self.center[1], "bottom": self.center[1] - height, "center": self.center[1] - height / 2}[self.anchor]
        return _snap(self.center[0] - width / 2, size), _snap(top, size)

    def _morph(self, time):
        """(dibujo de partida, de llegada, avance) si en ese momento se está transformando, o None."""
        index = self._current_index(time)
        changed_at = self.changes[index][0]
        if self.morph_seconds <= 0 or index == 0 or time - changed_at >= self.morph_seconds:
            return None
        return self.changes[index - 1][1], self.changes[index][1], (time - changed_at) / self.morph_seconds

    def _draw(self, canvas, time):
        morph = self._morph(time)
        if morph is not None:
            size = round(self.pixel_size * self._presence(time))
            frame = morph_frame(Drawing(morph[0]), Drawing(morph[1]), morph[2], size, self.anchor)
            if frame is None:
                return
            left, top = self._place(*reference_size(frame), size)
            paste_rgba(canvas, frame.image, left - frame.reference_offset[0],
                       top - frame.reference_offset[1] + _bob(time, self.start, size))
            return
        changed_at, prop = self._current(time)
        bounce = 1 if self.morph_seconds <= 0 and changed_at > self.start and time - changed_at < SWAP_BOUNCE_SECONDS else 0
        size = round(self.pixel_size * self._presence(time)) + bounce
        if size <= 0:
            return
        image = make_prop(prop, size)
        left, top = self._place(image.width, image.height, size)
        paste_rgba(canvas, image, left, top + _bob(time, self.start, size))


class SpinningGears(Overlay):
    """Dos engranajes pixel que giran engranados (uno grande y uno chico, en sentido contrario): «engineering»,
    «sistema». Si tapan la cara, el render los corre hacia el costado (avoid_face=False los deja quietos)."""
    layout_label = "engranajes que giran"

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero (para la zona segura)."""
        self.center = (self.center[0] + delta_x, self.center[1] + delta_y)

    def __init__(self, start, end, center, pixel_size=6, radius_cells=10, avoid_face=True):
        super().__init__(start, end)
        self.center, self.pixel_size, self.radius_cells = center, int(pixel_size), int(radius_cells)
        self.avoids_face = bool(avoid_face)

    def _draw(self, canvas, time):
        size = round(self.pixel_size * self._presence(time))
        if size <= 0:
            return
        turns = GEAR_TURNS_PER_SECOND * (time - self.start)
        small_radius = max(4, round(self.radius_cells * SMALL_GEAR_RATIO))
        big = make_gear(gear_angle_step(360 * turns, 8), size, self.radius_cells, 8)
        small = make_gear(gear_angle_step(-360 * turns / SMALL_GEAR_RATIO + 22.5, 6), size, small_radius, 6)
        distance = (self.radius_cells + small_radius + 2) * size
        big_center = (self.center[0] - distance * 0.35, self.center[1] + distance * 0.15)
        small_center = (big_center[0] + distance * 0.8, big_center[1] - distance * 0.6)
        for image, (center_x, center_y) in ((big, big_center), (small, small_center)):
            paste_rgba(canvas, image, _snap(center_x - (image.width - size) / 2, size),
                       _snap(center_y - (image.height - size) / 2, size))


class PromptBubble(Overlay):
    """Globo de chat pixel con un pedido que se escribe mientras se dice: aparece en start y cada palabra de words
    (WordSpec, con su momento) se escribe en su momento, con el espacio normal y en renglones de hasta width."""
    layout_label = "globo de chat con el pedido"

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero (para la zona segura)."""
        self.center = (self.center[0] + delta_x, self.center[1] + delta_y)

    def __init__(self, start, end, center, words, width=640, font_size=52, pixel_size=6):
        super().__init__(start, end)
        if not words:
            raise ValueError("PromptBubble: hace falta al menos una palabra")
        self.center, self.words, self.width = center, list(words), int(width)
        self.font_size, self.pixel_size = int(font_size), int(pixel_size)
        self.font = load_font(FONT_GROTESK, self.font_size)
        self.lines = self._wrap()
        self.bubble = self._bubble()

    def _wrap(self):
        """Los renglones: listas de (palabra, x) con el espacio normal, sin pasarse del ancho."""
        space = self.font.getlength(" ")
        lines, current, cursor = [], [], 0.0
        for word in self.words:
            advance = self.font.getlength(word.text)
            if current and cursor + space + advance > self.width:
                lines.append(current)
                current, cursor = [], 0.0
            x = cursor + (space if current else 0.0)
            current.append((word, x))
            cursor = x + advance
        lines.append(current)
        return lines

    def _bubble(self):
        ascent, descent = self.font.getmetrics()
        text_width = max(x + self.font.getlength(word.text) for line in self.lines for word, x in line)
        width_px = text_width + 2 * BUBBLE_PADDING_PX
        height_px = len(self.lines) * (ascent + descent) * BUBBLE_LINE_GAP + 2 * BUBBLE_PADDING_PX
        cells_wide, cells_high = math.ceil(width_px / self.pixel_size), math.ceil(height_px / self.pixel_size)
        left = top = MARGIN_CELLS * DETAIL
        width, height = cells_wide * DETAIL, cells_high * DETAIL
        tail = BUBBLE_TAIL_CELLS * DETAIL
        layer = Image.new("RGBA", (width + 2 * left, height + tail + 2 * top))
        draw = ImageDraw.Draw(layer)
        draw.rounded_rectangle((left, top, left + width - 1, top + height - 1), radius=3*DETAIL, fill=CHAT_BLUE)
        tail_x = left + width - 8*DETAIL
        draw.polygon([(tail_x, top + height - 1), (tail_x + 5*DETAIL, top + height + tail - 1),
                      (tail_x + 4*DETAIL, top + height - 1)], fill=CHAT_BLUE)
        big = display_size(outline_cells(layer, DETAIL), self.pixel_size)
        self.text_origin = ((MARGIN_CELLS * self.pixel_size) + BUBBLE_PADDING_PX,
                            (MARGIN_CELLS * self.pixel_size) + BUBBLE_PADDING_PX)
        return _with_hard_shadow(big, self.pixel_size)

    def _draw(self, canvas, time):
        presence = self._presence(time)
        if presence <= 0.02:
            return
        bubble = self.bubble.copy()
        draw = ImageDraw.Draw(bubble)
        ascent, descent = self.font.getmetrics()
        for line_index, line in enumerate(self.lines):
            y = self.text_origin[1] + line_index * (ascent + descent) * BUBBLE_LINE_GAP
            for word, x in line:
                if word.start <= time:
                    draw.text((self.text_origin[0] + x, y), word.text, font=self.font, fill=INK + (255,))
        scale = presence   # ya trae el rebote de la entrada y el achique de la salida
        if abs(scale - 1) > 0.01:
            bubble = bubble.resize((max(1, round(bubble.width * scale)), max(1, round(bubble.height * scale))),
                                   Image.Resampling.NEAREST)
        paste_rgba(canvas, bubble, self.center[0] - bubble.width / 2, self.center[1] - bubble.height / 2)
