"""Bloques de texto animados: pilas de palabras, títulos serif + pesada y subtítulos palabra por palabra."""
import math
from dataclasses import dataclass, field, replace

from PIL import Image

from constants import (ACCENT_MIN_SATURATION, BLOCK_EXIT_SECONDS, ENTRANCE_BLUR_PX, ENTRANCE_DISTANCE_PX,
                       EXIT_BLUR_RADIUS_PX, EXIT_DROP_PX, FADE_BLUR_RADIUS_PX, FONT_WEIGHTS, RECEDE_SECONDS,
                       SLAM_BLUR_RADIUS_PX, SLAM_START_SCALE, STACK_LINE_ADVANCE_EM, TEXT_LEAD_SECONDS, TITLE_LINE_GAP_EM,
                       WHITE, WORD_ENTRANCE_SECONDS, WORD_SPACE_EM, YELLOW)
from layout_record import word_part
from motion import (clamp01, directional_blur, ease_in_cubic, ease_in_out_cubic, ease_out_back, ease_out_cubic,
                    gaussian_blur_rgba, lerp, multiply_alpha, paste_rgba)
from typography import (GROTESK, GROTESK_ON_LIGHT, HEAVY, HEAVY_ON_LIGHT, SERIF, SERIF_ON_LIGHT, fit_size, ink_extent,
                        is_glowing, load_font, render_sprite)

# De dónde viene cada palabra al entrar (vector unitario hacia su punto de partida).
ENTRANCE_DIRECTIONS = {
    "from_right": (1.0, 0.0),
    "from_left": (-1.0, 0.0),
    "from_below": (0.0, 1.0),
    "from_above": (0.0, -1.0),
}
DEFAULT_STACK_ENTRANCES = ("from_right", "from_below", "from_left", "from_below")
LINE_STYLES = {"serif": SERIF, "heavy": HEAVY, "grotesk": GROTESK}
LINE_STYLES_ON_LIGHT = {"serif": SERIF_ON_LIGHT, "heavy": HEAVY_ON_LIGHT, "grotesk": GROTESK_ON_LIGHT}
TITLE_ENTRANCES = {"serif": "fade", "heavy": "slam", "grotesk": "from_below"}
EXIT_STYLES = ("drop", "rise", "blur", "fade", "cut")
EARLY_VISIBILITY_SECONDS = 0.05
KARAOKE_ENTRANCE_SECONDS = 0.10
ALL_LAYERS = "all"
BEHIND_LAYER = "behind"
FRONT_LAYER = "front"
LAYERS = (ALL_LAYERS, BEHIND_LAYER, FRONT_LAYER)


@dataclass
class WordSpec:
    """Una palabra a mostrar y cuándo entra. marker: color de un resaltador detrás (para fondos claros)."""
    text: str
    start: float
    color: tuple = WHITE
    scale: float = 1.0
    marker: tuple = None


def _sprite(word, style, size):
    return render_sprite(word.text, style, int(size * word.scale), word.color, is_glowing(word.color), word.marker)


def is_accent(color):
    """¿Es un color de acento (amarillo, rojo…) y no blanco, gris o negro? Lo dice el layout («accent»)."""
    if color is None:
        return False
    red, green, blue = color[:3]
    return max(red, green, blue) - min(red, green, blue) >= ACCENT_MIN_SATURATION


@dataclass
class PlacedWord:
    """Palabra ubicada respecto del ancla de su bloque. width es el ancho del texto (sin sombra ni brillo); color y
    weight (el grosor de su tipografía: heavy, bold o regular) van al layout, para saber si se distingue de Instagram."""
    image: Image.Image
    center_x: float
    center_y: float
    start: float
    entrance: str
    width: float = 0.0
    behind_subject: bool = False
    text: str = ""
    color: tuple = None
    weight: str = None
    web_type: tuple = None
    motion_frames: dict = field(default_factory=dict, repr=False, compare=False)
    accent_until: float | None = None  # Video time when the next spoken item takes focus.


@dataclass
class Recede:
    """En «time» el bloque se achica a «scale» y se corre a «anchor» (como el «So» de la referencia)."""
    time: float
    anchor: tuple
    scale: float


@dataclass
class TitleLine:
    """Una línea de título. Las palabras van siempre con el espacio normal: nunca se reparten a lo ancho
    (regla de Guido: no quiere huecos grandes entre palabras). behind_subject la pone detrás de la persona."""
    kind: str
    words: list
    size: int = None
    behind_subject: bool = False


@dataclass
class WordBlock:
    """Grupo de palabras que entran de a una y salen juntas.

    behind_subject=True pone todas sus palabras detrás de la persona; si no, cada palabra conserva lo que le
    haya marcado su línea (por ejemplo, la pesada detrás de la cabeza y la serif de abajo adelante).
    """
    words: list
    anchor: tuple
    end: float
    exit_style: str = "drop"
    behind_subject: bool = False
    recede: Recede = None
    entrance_seconds: float = WORD_ENTRANCE_SECONDS
    lead_seconds: float = TEXT_LEAD_SECONDS
    _scaled_cache: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        if self.exit_style not in EXIT_STYLES:
            raise ValueError(f"WordBlock: salida «{self.exit_style}» desconocida; usá una de {EXIT_STYLES}")
        self.start = min(word.start for word in self.words)
        if self.behind_subject:
            for word in self.words:
                word.behind_subject = True

    def __getstate__(self):
        """The enlarged copies are made again: they do not travel to another process nor define how the block looks."""
        return {**self.__dict__, "_scaled_cache": {}}

    def moment_at(self, video_time):
        """El momento del bloque que se dibuja en el cuadro de video_time: va adelantado lead_seconds, así cada palabra
        termina de entrar justo cuando empieza a sonar (su start es el de la voz en la transcripción)."""
        return video_time + self.lead_seconds

    def video_time_of(self, moment):
        """Lo contrario de moment_at: en qué momento del video se ve ese momento del bloque."""
        return moment - self.lead_seconds

    def has_words_behind(self):
        return any(word.behind_subject for word in self.words)

    def translate(self, delta_x, delta_y):
        """Corre el bloque entero: el ancla y, si se aleja (recede), también el lugar adonde va. Así toda la animación
        queda corrida igual (correr solo el ancla se iba perdiendo durante el recede). Los gráficos tienen el mismo
        método: la zona segura y la legibilidad corren cualquier elemento igual."""
        self.anchor = (self.anchor[0] + delta_x, self.anchor[1] + delta_y)
        if self.recede is not None:
            self.recede = replace(self.recede, anchor=(self.recede.anchor[0] + delta_x, self.recede.anchor[1] + delta_y))

    def layout_label(self):
        """Lo que dice el bloque, para el layout del reel (y para los avisos de la zona segura)."""
        return " ".join(word.text for word in self.words if word.text) or "texto"

    @property
    def visible_until(self):
        """Exclusive end in block time, including the exit animation."""
        return self.end + (0 if self.exit_style == "cut" else BLOCK_EXIT_SECONDS)

    def is_visible(self, time):
        return self.start - EARLY_VISIBILITY_SECONDS <= time < self.visible_until

    def _block_transform(self, time):
        anchor_x, anchor_y = self.anchor
        if not self.recede or time < self.recede.time:
            return anchor_x, anchor_y, 1.0, (0.0, 0.0)
        progress = clamp01((time - self.recede.time) / RECEDE_SECONDS)
        eased = ease_in_out_cubic(progress)
        target_x, target_y = self.recede.anchor
        speed = math.sin(math.pi * progress)
        blur = ((target_x - anchor_x) * 0.16 * speed, (target_y - anchor_y) * 0.16 * speed)
        return lerp(anchor_x, target_x, eased), lerp(anchor_y, target_y, eased), lerp(1.0, self.recede.scale, eased), blur

    def _scaled(self, word_index, image, scale):
        """La palabra achicada, con la escala redondeada a centésimos: así la imagen es la misma venga del cuadro que
        venga (antes se guardaba la del primer cuadro que pasaba por ahí y el resultado dependía del orden)."""
        if abs(scale - 1) < 0.01:
            return image
        scale = round(scale, 2)
        key = (word_index, scale)
        if key not in self._scaled_cache:
            size = (max(1, int(image.width * scale)), max(1, int(image.height * scale)))
            self._scaled_cache[key] = image.resize(size, Image.Resampling.BICUBIC)
        return self._scaled_cache[key]

    def draw(self, canvas, time, layer=ALL_LAYERS, only_word=None):
        """Dibuja las palabras visibles. layer elige cuáles: todas, solo las de detrás o solo las de adelante;
        only_word, una sola palabra (por su número en el bloque), para medir cuánto se ve."""
        if layer not in LAYERS:
            raise ValueError(f"WordBlock.draw: capa «{layer}» desconocida; usá una de {LAYERS}")
        if not self.is_visible(time):
            return
        anchor_x, anchor_y, block_scale, recede_blur = self._block_transform(time)
        receding = self.recede is not None and self.recede.time <= time < self.recede.time + RECEDE_SECONDS
        exit_progress = 0.0
        if time >= self.end:
            if self.exit_style == "cut":
                return
            exit_progress = clamp01((time - self.end) / BLOCK_EXIT_SECONDS)
        for word_index, word in enumerate(self.words):
            if only_word is not None and word_index != only_word:
                continue
            if time < word.start - EARLY_VISIBILITY_SECONDS:
                continue
            if (layer == BEHIND_LAYER and not word.behind_subject) or (layer == FRONT_LAYER and word.behind_subject):
                continue
            stable = time < word.start or (
                time + 1e-9 >= word.start + self.entrance_seconds and not exit_progress and not receding)
            with word_part(word_index + 1, word.text or "palabra", is_accent(word.color), word.weight, stable=stable):
                self._draw_word(canvas, word_index, word, time, anchor_x, anchor_y, block_scale, exit_progress,
                                recede_blur)

    def _draw_word(self, canvas, word_index, word, time, anchor_x, anchor_y, block_scale, exit_progress, recede_blur):
        from kinetic_graphics import sprite_at
        sprite = sprite_at(word.motion_frames, self.video_time_of(time))
        if sprite is None:
            resting = word.motion_frames.get("rest", word.image)
            image = self._scaled(word_index, resting, block_scale)
        else:
            image = sprite if block_scale == 1 else sprite.resize(
                tuple(max(1, round(side * block_scale)) for side in sprite.size), Image.Resampling.BICUBIC)
        if word.accent_until is not None and self.video_time_of(time) >= word.accent_until:
            # Desaturate the finished word without retriggering its entrance or changing its box.
            gray = image.convert("L")
            image = Image.merge("RGBA", (gray, gray, gray, image.getchannel("A")))
        offset_x = offset_y = 0.0
        blur_x, blur_y = recede_blur
        gaussian_radius = 0.0
        opacity = 1.0
        animation_scale = 1.0
        progress = clamp01((time - word.start) / self.entrance_seconds)
        if sprite is not None:
            direction_x, direction_y = ENTRANCE_DIRECTIONS.get(word.entrance, (0, 0))
            remaining = (1 - ease_out_cubic(progress)) * ENTRANCE_DISTANCE_PX * block_scale
            offset_x, offset_y = direction_x * remaining, direction_y * remaining
        elif progress < 1:
            eased = ease_out_cubic(progress)
            if word.entrance in ENTRANCE_DIRECTIONS:
                direction_x, direction_y = ENTRANCE_DIRECTIONS[word.entrance]
                remaining = (1 - eased) * ENTRANCE_DISTANCE_PX * block_scale
                offset_x += direction_x * remaining
                offset_y += direction_y * remaining
                strength = ENTRANCE_BLUR_PX * (1 - progress) ** 1.5 * block_scale
                blur_x += direction_x * strength
                blur_y += direction_y * strength
                opacity = clamp01(progress * 3)
            elif word.entrance == "slam":
                animation_scale = lerp(SLAM_START_SCALE, 1.0, eased)
                gaussian_radius = SLAM_BLUR_RADIUS_PX * (1 - progress)
                opacity = clamp01(progress * 2.5)
            elif word.entrance == "pop":
                animation_scale = lerp(0.55, 1.0, ease_out_back(progress))
                opacity = clamp01(progress * 3)
            else:
                gaussian_radius = FADE_BLUR_RADIUS_PX * (1 - progress)
                opacity = progress
        if exit_progress > 0:
            accelerated = ease_in_cubic(exit_progress)
            if self.exit_style == "drop":
                offset_y += EXIT_DROP_PX * accelerated
                blur_y += 100 * exit_progress
            elif self.exit_style == "rise":
                offset_y -= EXIT_DROP_PX * accelerated
                blur_y -= 100 * exit_progress
            elif self.exit_style == "blur":
                gaussian_radius = max(gaussian_radius, EXIT_BLUR_RADIUS_PX * exit_progress)
                animation_scale *= 1 + 0.07 * exit_progress
            opacity *= 1 - exit_progress
        if opacity <= 0.01:
            return
        if abs(animation_scale - 1) > 0.01:
            size = (max(1, int(image.width * animation_scale)), max(1, int(image.height * animation_scale)))
            image = image.resize(size, Image.Resampling.BILINEAR)
        if gaussian_radius > 0:
            image = gaussian_blur_rgba(image, gaussian_radius)
        width, height = image.size
        image, shift_x, shift_y = directional_blur(image, blur_x, blur_y)
        image = multiply_alpha(image, opacity)
        center_x = anchor_x + word.center_x * block_scale + offset_x
        center_y = anchor_y + word.center_y * block_scale + offset_y
        paste_rgba(canvas, image, center_x - width / 2 + shift_x, center_y - height / 2 + shift_y)


def _rotate_point(x, y, tilt_deg):
    """Giro antihorario (visual) con el eje y hacia abajo."""
    radians = math.radians(tilt_deg)
    return x * math.cos(radians) + y * math.sin(radians), -x * math.sin(radians) + y * math.cos(radians)


def _place(sprite, center_x, center_y, start, entrance, tilt_deg, behind_subject=False, word=None, style=None):
    """La palabra (WordSpec) ya dibujada con su tipografía (style), ubicada y girada."""
    image = sprite.image if abs(tilt_deg) < 0.05 else sprite.image.rotate(tilt_deg, Image.Resampling.BICUBIC, expand=True)
    rotated_x, rotated_y = _rotate_point(center_x, center_y, tilt_deg)
    return PlacedWord(image, rotated_x, rotated_y, start, entrance, sprite.width, behind_subject,
                      word.text if word else "", word.color if word else None, _weight(style),
                      (style, sprite.size) if word and not word.marker and not tilt_deg and sprite.size else None)


def _weight(style):
    """El grosor de una tipografía, como lo dice el layout (None si no es de las del motor)."""
    return FONT_WEIGHTS.get(style.font_path) if style is not None else None


def _word_centers_x(sprites, space, align):
    """Centros horizontales de las palabras de una línea.

    Es el único lugar que reparte palabras en una línea, y siempre usa el espacio normal: nunca se estira una
    línea para llenar un ancho (eso deja huecos grandes entre palabras y no se ve bien).
    """
    line_width = sum(sprite.width for sprite in sprites) + space * (len(sprites) - 1)
    x_cursor = {"left": 0.0, "right": -line_width, "center": -line_width / 2}[align]
    centers = []
    for sprite in sprites:
        centers.append(x_cursor + sprite.width / 2)
        x_cursor += sprite.width + space
    return centers


def build_stack(lines, size, align="left", tilt_deg=0.0, entrances=DEFAULT_STACK_ENTRANCES, style=GROTESK,
                line_advance_em=STACK_LINE_ADVANCE_EM):
    """Pila de líneas apretadas (interlineado negativo) alineada al ancla: izquierda, derecha o centro."""
    placed = []
    y_cursor = 0.0
    entrance_index = 0
    for line in lines:
        line_size = int(size * max(word.scale for word in line))
        sprites = [_sprite(word, style, size) for word in line]
        line_height = max(sprite.height for sprite in sprites)
        for word, sprite, center_x in zip(line, sprites, _word_centers_x(sprites, WORD_SPACE_EM * line_size, align)):
            center_y = y_cursor + line_height - sprite.height / 2
            placed.append(_place(sprite, center_x, center_y, word.start, entrances[entrance_index % len(entrances)], tilt_deg,
                                 word=word, style=style))
            entrance_index += 1
        y_cursor += line_size * line_advance_em
    return placed


def build_title(lines, max_width, heavy_max_size=190, serif_size=74, grotesk_size=110, tilt_deg=0.0,
                fit_each_heavy_line=False, on_light_background=False):
    """Título centrado: líneas serif finas y líneas en mayúscula pesada, con el espacio normal entre palabras.

    Las líneas pesadas comparten tamaño (el de la más ancha) o, con fit_each_heavy_line, cada una llena el ancho
    agrandando la letra (como «HERE IS / MY / INTRODUCTION» en la referencia), nunca separando las palabras.
    """
    heavy_texts = [" ".join(word.text for word in line.words) for line in lines if line.kind == "heavy"]
    heavy_size = fit_size(heavy_texts, HEAVY, max_width, heavy_max_size) if heavy_texts else heavy_max_size
    placed = []
    previous_ink_bottom = None
    previous_size = None
    for line in lines:
        style = (LINE_STYLES_ON_LIGHT if on_light_background else LINE_STYLES)[line.kind]
        line_text = " ".join(word.text for word in line.words)
        if line.kind == "heavy" and fit_each_heavy_line and not line.size:
            size = fit_size([line_text], HEAVY, max_width, heavy_max_size)
        else:
            size = line.size or {"serif": serif_size, "heavy": heavy_size, "grotesk": grotesk_size}[line.kind]
        ink_top, ink_bottom = ink_extent(line_text, style, size)
        # Las líneas se separan por la tinta visible (no por la caja): así una serif nunca se mete debajo de la
        # pesada, tenga o no tildes o letras que bajan.
        if previous_ink_bottom is None:
            box_top = 0.0
        else:
            box_top = previous_ink_bottom + TITLE_LINE_GAP_EM * min(size, previous_size) - ink_top
        sprites = [_sprite(word, style, size) for word in line.words]
        for word, sprite, center_x in zip(line.words, sprites, _word_centers_x(sprites, WORD_SPACE_EM * size, "center")):
            placed.append(_place(sprite, center_x, box_top + sprite.height / 2, word.start, TITLE_ENTRANCES[line.kind],
                                 tilt_deg, line.behind_subject, word, style))
        previous_ink_bottom = box_top + ink_bottom
        previous_size = size
    return placed


# Fit mixed case, italics and capitals on a common baseline. The font still belongs to the active brand.
CAPTION_BASE = replace(SERIF, tracking_em=-0.009)
CAPTION_ACCENT = replace(HEAVY, tracking_em=-0.006)
CAPTION_WORD_SPACE = 0.22
CAPTION_LINE_GAP = 12


def build_mixed_title(rows, max_width, *, body_size=87, accent_size=121, max_height=232):
    """Lay out a spoken phrase. Only its yellow focus uses the display face, including within a line."""
    if not rows or not all(rows):
        raise ValueError("Subtítulo mixto. Indicá al menos una palabra en cada línea.")
    for percent in range(100, 53, -2):
        placed = []
        top = 0
        for row in rows:
            line = []
            for word in row:
                accent = word.color == YELLOW
                style = CAPTION_ACCENT if accent else CAPTION_BASE
                size = round((accent_size if accent else body_size) * percent / 100)
                visible = replace(word, text=word.text.upper() if accent else word.text, scale=1.0)
                sprite = _sprite(visible, style, size)
                ascent, descent = load_font(style.font_path, size).getmetrics()
                upper, lower = ink_extent(visible.text, style, size)
                line.append((visible, style, sprite, (descent - ascent) / 2, upper - ascent, lower - ascent))
            sprites = [entry[2] for entry in line]
            space = round(min(sprite.size for sprite in sprites) * CAPTION_WORD_SPACE)
            centers = _word_centers_x(sprites, space, "center")
            baseline = top - min(entry[4] for entry in line)
            top = baseline + max(entry[5] for entry in line)
            if centers[-1] * 2 + sprites[-1].width > max_width or top > max_height:
                break
            for (word, style, sprite, offset, _, _), center in zip(line, centers, strict=True):
                entrance = "slam" if style == CAPTION_ACCENT else "fade"
                placed.append(_place(sprite, center, baseline + offset, word.start, entrance, 0,
                                     word=word, style=style))
            top += CAPTION_LINE_GAP
        else:
            return placed
    raise ValueError("Subtítulo mixto. Repartí el concepto entre líneas o acortá el texto para que entre completo.")


def build_karaoke(words, anchor, size, end, style=GROTESK, entrance="pop"):
    """Una palabra por vez en el mismo lugar: cada una dura hasta que empieza la siguiente."""
    blocks = []
    for index, word in enumerate(words):
        word_end = words[index + 1].start if index + 1 < len(words) else end
        sprite = _sprite(word, style, size)
        placed = [PlacedWord(sprite.image, 0.0, 0.0, word.start, entrance, sprite.width, text=word.text, color=word.color,
                             weight=_weight(style), web_type=None if word.marker else (style, sprite.size))]
        # Sin adelanto: cada palabra dura hasta que entra la siguiente, y adelantada se iría antes de sonar (en
        # IMG_4554, «que» y «y» desaparecían antes de decirlas). Con el «pop» se lee casi al instante (opacidad plena
        # en un tercio de la entrada).
        blocks.append(WordBlock(placed, anchor, word_end, exit_style="cut", entrance_seconds=KARAOKE_ENTRANCE_SECONDS,
                                lead_seconds=0.0))
    return blocks
