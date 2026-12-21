"""Capas animadas que no son texto, en pixel art: el robotito (saluda, enseña con su puntero, cruza corriendo),
el «level up», el botón «Seguir» con la manito y el cronómetro que gira rápido.

Se comportan como los bloques de texto para el render: is_visible, has_words_behind y draw(canvas, time, layer).
Siempre van adelante de la persona. Lo pixelado crece de a píxeles enteros para que no se deforme.
"""
import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from constants import FONT_GROTESK, WHITE
from layout_record import KIND_GRAPHIC, LetterLook, composite_layer, lettering
from motion import clamp01, ease_out_cubic, lerp, multiply_alpha, paste_rgba, spring_path, spring_pop
from pixel_assets import (PIXEL_INK, PIXEL_WHITE, PIXEL_YELLOW, PIXEL_YELLOW_LIGHT, draw_pixel_stick,
                          make_pixel_hand, make_pixel_star, make_pixel_stopwatch, make_pixel_text, pixel_layer,
                          upscale_layer)
from pixel_detail import DETAIL
from pixel_robot import DEFAULT_LOOK, PIXEL_LOOKS, pixel_size_for, render_pixel_robot, shoulder_cell
from robot import RobotPose
from reel_contracts import WEIGHT_HEAVY  # noqa: E402  (layout_record ya sumó verification/ al sys.path)
from text_layers import BEHIND_LAYER, is_accent
from typography import load_font
from ui_elements import make_follow_button

POP_SECONDS = 0.25          # lo que tarda en asentarse el resorte con que aparece cada gráfico (M23)
LEAVE_SECONDS = 0.15
LEVEL_TITLE_POP_SECONDS = 0.28
WAVE_PERIOD_SECONDS = 0.5
WAVE_SWING_DEG = 24
HOVER_BOB_PX = 10
HOVER_PERIOD_SECONDS = 1.1
ARM_ANGLE_STEP_DEG = 3
IDLE_RIGHT_ARM_DEG = 68
IDLE_LEFT_ARM_DEG = 112
FLAME_FLICKER_SECONDS = 0.08
ROBOT_LOOK = DEFAULT_LOOK

# El robotito enseña: levanta el brazo, el puntero crece hasta las palabras y en cada golpe se retira y vuelve.
TEACH_RAISE_SECONDS = 0.22
TEACH_PULL_SECONDS = 0.12
TEACH_PULL_CELLS = 3
TEACH_SPARK_SECONDS = 0.30

# El robotito corre: un paso cada RUN_STEP_SECONDS.
RUN_STEP_SECONDS = 0.13
RUN_BOB_PX = 14
RUN_LEG_SWING_DEG = 40
RUN_ARM_SWING_DEG = 45
RUN_GHOSTS = ((70, 0.28), (140, 0.12))
RUN_SPEED_LINES = ((0.30, 26), (0.48, 18), (0.66, 30), (0.84, 16))
RUN_DUST_SECONDS = 0.32
RUN_DUST_COLOR = (238, 232, 226)

# Cronómetro pixel que gira cada vez más rápido.
STOPWATCH_SWEEP_PER_TURN_DEG = 42
STOPWATCH_MAX_SWEEP_DEG = 300
STOPWATCH_SHAKE_HZ = 13
STOPWATCH_MOTION_MARKS = ((-24, -8), (-26, 2), (24, -4), (26, 6))

# «Level up» pixel: barra de experiencia por bloques, «+XP» que flota, estrellitas y «LEVEL UP!».
LEVEL_TEXT = "LEVEL UP!"
XP_TEXT = "+XP"
XP_LABEL = "XP"
XP_START_RATIO = 0.10
XP_BEFORE_LEVEL_RATIO = 0.88
XP_STEP_SECONDS = 0.16
XP_POPUP_SECONDS = 0.5
XP_POPUP_RISE_CELLS = 7
XP_BAR_CELLS = (46, 6)
XP_SEGMENT_CELLS = 5
STAR_COUNT = 12
LEVEL_TITLE_GAP_CELLS = 0
# Las letras pixel son de trazo grueso (una celda entera): en la zona de precaución se juzgan como un texto pesado. El
# «LEVEL UP!» va aparte en el layout («letters»); «XP» y «+XP» son chicas y siguen como parte del gráfico.
PIXEL_LETTERS_WEIGHT = WEIGHT_HEAVY
LEVEL_TITLE_COLOR = PIXEL_YELLOW
LEVEL_TITLE_LAYOUT_SUFFIX = "title"
LEVEL_TITLE_LOOK = LetterLook(accent=is_accent(LEVEL_TITLE_COLOR), weight=PIXEL_LETTERS_WEIGHT)


@dataclass(frozen=True)
class FaceShift:
    """Cuánto se corre a lo ancho un gráfico en cada momento para no tapar la cara (lo arma face_avoidance.py).

    points es ((segundo, píxeles), …) en orden: entre dos puntos con distinto corrimiento el gráfico se desliza con un
    resorte (motion.spring_path: la suma de un resorte por cada cambio de lugar, que se pasa apenas y vuelve, M23);
    entre dos iguales, o antes del primero y después del último, queda quieto. Dos puntos casi juntos son un salto (en
    un corte de cámara, donde cambia todo el cuadro). El corrimiento es siempre de píxeles enteros. hops son los
    momentos en que salta al otro lado de la cara sin un corte: ahí se achica hasta desaparecer (LEAVE_SECONDS), salta y
    vuelve a crecer con un resorte (POP_SECONDS), como cuando entra y sale."""
    points: tuple
    hops: tuple = ()

    def at(self, time):
        """El corrimiento a lo ancho (píxeles enteros) en ese momento: una función pura del tiempo, sin simular nada
        cuadro a cuadro (se dibuja igual en cualquier proceso del render)."""
        return int(round(spring_path(time, self.points)))

    def presence(self, time):
        """La escala por los saltos al otro lado de la cara (1 lejos de un salto, 0 justo en el salto)."""
        scale = 1.0
        for hop in self.hops:
            if hop - LEAVE_SECONDS <= time < hop:
                scale *= ease_out_cubic(clamp01((hop - time) / LEAVE_SECONDS))
            elif hop <= time < hop + POP_SECONDS:
                scale *= spring_pop(time - hop, POP_SECONDS)
        return scale


class Overlay:
    """Base: una animación con principio y fin, dibujada siempre adelante.

    avoids_face dice si el render lo corre hacia el costado del área segura cuando tapa la cara (face_avoidance.py): lo
    hacen los gráficos que van al costado de la cabeza (los objetos pixel, los engranajes, el cronómetro, el robotito
    que saluda). Cada uno se puede dejar quieto con avoid_face=False al crearlo (o poniendo avoids_face = False).
    face_shift (un FaceShift) es cuánto se corre en cada momento: se suma al dibujarlo, sin cambiar dónde lo puso el
    plan."""
    LAYOUT_KIND = KIND_GRAPHIC
    layout_label = "gráfico"
    layout_scene = None     # nombre de la escena gráfica que forma (para avisar si se repite o dura muy poco)
    crosses_frame = False   # True si a propósito entra por un costado y sale por el otro (no se acomoda a lo ancho)
    avoids_face = False     # True si el render lo corre hacia el costado cuando tapa la cara (face_avoidance.py)
    face_shift = None       # FaceShift: cuánto se corre a lo ancho en cada momento para no tapar la cara

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero: cada gráfico sabe qué puntos lo ubican (pie, centro, piso…)."""
        raise NotImplementedError(f"{type(self).__name__}.translate: falta decir cómo se corre este gráfico")

    def __init__(self, start, end):
        self.start = start
        self.end = end

    def is_visible(self, time):
        return self.start <= time < self.end

    def has_words_behind(self):
        return False

    def draw(self, canvas, time, layer="all"):
        if layer == BEHIND_LAYER or not self.is_visible(time):
            return
        shift = self.face_shift.at(time) if self.face_shift is not None else 0
        if not shift:
            self._draw(canvas, time)
            return
        self.translate(shift, 0)   # enteros: al volver queda exactamente donde lo puso el plan
        try:
            self._draw(canvas, time)
        finally:
            self.translate(-shift, 0)

    def _presence(self, time):
        """Escala de aparición (crece con un resorte: se pasa un poco y vuelve, M23), de salida (se achica al irse) y
        de los saltos al otro lado de la cara (face_shift). Es una función pura del tiempo, así que da lo mismo en un
        cuadro suelto que en el render entero."""
        appear = spring_pop(time - self.start, POP_SECONDS)
        leave = ease_out_cubic(clamp01((self.end - time) / LEAVE_SECONDS))
        hop = self.face_shift.presence(time) if self.face_shift is not None else 1.0
        return max(0.0, appear * leave * hop)

    def _draw(self, canvas, time):
        raise NotImplementedError


def _quantized(angle):
    return round(angle / ARM_ANGLE_STEP_DEG) * ARM_ANGLE_STEP_DEG


def _snap(value, pixel_size):
    return round(value / pixel_size) * pixel_size


def _flame(time):
    """El fueguito del propulsor titila entre alto y bajo."""
    return 1.0 if int(time / FLAME_FLICKER_SECONDS) % 2 == 0 else 0.5


def _robot_height(height, presence):
    """Alto del robotito mientras aparece, en pasos de píxel entero (crece sin deformarse)."""
    canvas_height = PIXEL_LOOKS[ROBOT_LOOK].canvas[1]
    pixel_size = max(0, round(height * presence / canvas_height))
    return pixel_size * canvas_height


class RobotWave(Overlay):
    """El robotito pixel aparece flotando sobre su propulsor y saluda con la mano. Va al costado de la cabeza: si la
    tapa, el render lo corre hacia el costado (avoid_face=False lo deja donde está)."""
    layout_label = "robotito que saluda"
    layout_scene = "robotito_saluda"

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero (para la zona segura)."""
        self.foot = (self.foot[0] + delta_x, self.foot[1] + delta_y)

    def __init__(self, start, end, foot, height, outfit="traje", avoid_face=True):
        super().__init__(start, end)
        self.foot = foot
        self.height = int(height)
        self.outfit = outfit
        self.avoids_face = bool(avoid_face)

    def _draw(self, canvas, time):
        height = _robot_height(self.height, self._presence(time))
        if height <= 0:
            return
        elapsed = time - self.start
        swing = math.sin(2 * math.pi * elapsed / WAVE_PERIOD_SECONDS)
        pose = RobotPose(right_arm_deg=_quantized(-62 + WAVE_SWING_DEG * swing), left_arm_deg=IDLE_LEFT_ARM_DEG,
                         happy_eyes=swing > 0.55, glow=_flame(time))
        robot = render_pixel_robot(pose, height, ROBOT_LOOK, self.outfit)
        bob = _snap(HOVER_BOB_PX * math.sin(2 * math.pi * elapsed / HOVER_PERIOD_SECONDS),
                    pixel_size_for(ROBOT_LOOK, height))
        paste_rgba(canvas, robot, self.foot[0] - robot.width / 2, self.foot[1] + bob - robot.height)


class RobotTeach(Overlay):
    """El robotito de profe aparece al costado y toca unas palabras con su puntero de maestro: en cada momento de
    tap_times el puntero se retira un poquito y vuelve a tocar, con una chispa. side dice con qué brazo (el de la
    izquierda o el de la derecha de la pantalla)."""
    layout_label = "robotito profe con puntero"
    layout_scene = "robotito_profe"

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero (para la zona segura)."""
        self.foot = (self.foot[0] + delta_x, self.foot[1] + delta_y)
        self.target = (self.target[0] + delta_x, self.target[1] + delta_y)

    def __init__(self, start, tap_times, end, foot, height, target, side="left", outfit="profesor"):
        super().__init__(start, end)
        if not tap_times:
            raise ValueError("RobotTeach: hace falta al menos un momento para tocar las palabras (tap_times)")
        if side not in ("left", "right"):
            raise ValueError(f"RobotTeach: side tiene que ser «left» o «right», no «{side}»")
        self.tap_times = tuple(tap_times)
        self.foot = foot
        self.height = int(height)
        self.target = target
        self.side = side
        self.outfit = outfit

    def _pull(self, time):
        """0 tocando las palabras; hasta 1 justo antes de cada golpe (el puntero se retira y vuelve)."""
        strongest = 0.0
        for tap_time in self.tap_times:
            if tap_time - TEACH_PULL_SECONDS <= time < tap_time:
                strongest = max(strongest, (time - (tap_time - TEACH_PULL_SECONDS)) / TEACH_PULL_SECONDS)
        return strongest

    def _spark(self, canvas, time, tip, pixel_size):
        for tap_time in self.tap_times:
            progress = (time - tap_time) / TEACH_SPARK_SECONDS
            if not 0 <= progress < 1:
                continue
            star = make_pixel_star(max(2, pixel_size // 2 + int(pixel_size * 0.5 * progress)))
            paste_rgba(canvas, multiply_alpha(star, 1 - progress ** 2), tip[0] - star.width / 2, tip[1] - star.height / 2)
            layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(layer)
            distance = pixel_size * (2 + 4 * progress)
            for angle in range(0, 360, 90):
                x = _snap(tip[0] + distance * math.cos(math.radians(angle + 45)), pixel_size)
                y = _snap(tip[1] + distance * math.sin(math.radians(angle + 45)), pixel_size)
                draw.rectangle((x, y, x + pixel_size - 1, y + pixel_size - 1), fill=PIXEL_WHITE[:3] + (int(255 * (1 - progress)),))
            composite_layer(canvas, layer)

    def _draw(self, canvas, time):
        height = _robot_height(self.height, self._presence(time))
        if height <= 0:
            return
        pixel_size = pixel_size_for(ROBOT_LOOK, height)
        look = PIXEL_LOOKS[ROBOT_LOOK]
        elapsed = time - self.start
        bob = _snap(HOVER_BOB_PX * math.sin(2 * math.pi * elapsed / HOVER_PERIOD_SECONDS), pixel_size)
        left = _snap(self.foot[0] - look.canvas[0] * pixel_size / 2, 1)
        top = self.foot[1] + bob - look.canvas[1] * pixel_size
        shoulder_x, shoulder_y = shoulder_cell(ROBOT_LOOK, self.side)
        shoulder = (left + shoulder_x * pixel_size, top + shoulder_y * pixel_size)
        pointing = math.degrees(math.atan2(self.target[1] - shoulder[1], self.target[0] - shoulder[0]))
        idle = IDLE_LEFT_ARM_DEG if self.side == "left" else IDLE_RIGHT_ARM_DEG
        raised = ease_out_cubic(clamp01((time - (self.tap_times[0] - TEACH_RAISE_SECONDS)) / TEACH_RAISE_SECONDS))
        arm = _quantized(lerp(idle, pointing, raised))
        tapping = any(0 <= time - tap_time < TEACH_SPARK_SECONDS for tap_time in self.tap_times)
        arms = {"left": IDLE_LEFT_ARM_DEG, "right": IDLE_RIGHT_ARM_DEG, self.side: arm}
        pose = RobotPose(left_arm_deg=arms["left"], right_arm_deg=arms["right"], happy_eyes=tapping, glow=_flame(time))
        robot = render_pixel_robot(pose, height, ROBOT_LOOK, self.outfit)
        paste_rgba(canvas, robot, left, top)
        if raised <= 0.05:
            return
        radians = math.radians(arm)
        hand = (shoulder[0] + math.cos(radians) * look.arm_length * pixel_size,
                shoulder[1] + math.sin(radians) * look.arm_length * pixel_size)
        reach = (self.target[0] - hand[0], self.target[1] - hand[1])
        length = math.hypot(*reach) or 1.0
        pull = self._pull(time) * TEACH_PULL_CELLS * pixel_size
        end = (hand[0] + reach[0] * raised - reach[0] / length * pull, hand[1] + reach[1] * raised - reach[1] / length * pull)
        tip = draw_pixel_stick(canvas, hand, end, pixel_size, (left, top))
        self._spark(canvas, time, tip, pixel_size)


class RobotRun(Overlay):
    """El robotito pixel cruza corriendo de izquierda a derecha con piernitas: brazos que bracean, mirada hacia
    adelante, estela, rayitas de velocidad y nubecitas de polvo en cada paso."""
    layout_label = "robotito que corre"
    layout_scene = "robotito_corre"
    crosses_frame = True

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero (para la zona segura)."""
        self.ground_y += delta_y   # cruza el cuadro entero: a lo ancho no se corre

    def __init__(self, start, end, ground_y, height, from_x=-260, to_x=1340, outfit="traje"):
        super().__init__(start, end)
        self.ground_y = ground_y
        self.height = int(height)
        self.from_x = from_x
        self.to_x = to_x
        self.outfit = outfit
        self.pixel_size = pixel_size_for(ROBOT_LOOK, self.height)

    def _center_x(self, time):
        return lerp(self.from_x, self.to_x, clamp01((time - self.start) / max(1e-6, self.end - self.start)))

    def _effects(self, canvas, time, center_x, robot):
        """Polvo de cada paso y rayitas de velocidad, en baja resolución."""
        pixel = self.pixel_size
        layer = pixel_layer(canvas.size, pixel)
        draw = ImageDraw.Draw(layer)
        step = 0
        while self.start + step * RUN_STEP_SECONDS <= time:
            step_time = self.start + step * RUN_STEP_SECONDS
            progress = (time - step_time) / RUN_DUST_SECONDS
            if 0 <= progress < 1:
                x = (self._center_x(step_time) - robot.width * 0.18) / pixel
                y = self.ground_y / pixel
                radius = lerp(1, 3, ease_out_cubic(progress))
                alpha = int(190 * (1 - progress))
                draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=RUN_DUST_COLOR + (alpha,))
                draw.ellipse((x - radius * 2.2, y - radius * 0.6, x - radius * 0.6, y + radius * 0.8),
                             fill=RUN_DUST_COLOR + (alpha,))
            step += 1
        right = (center_x - robot.width * 0.42) / pixel
        top = (self.ground_y - robot.height) / pixel
        for index, (height_ratio, length) in enumerate(RUN_SPEED_LINES):
            y = round(top + robot.height / pixel * height_ratio)
            wobble = 0.75 + 0.25 * math.sin(time * 23 + index * 1.7)
            draw.line([(right - length * wobble, y), (right, y)], fill=PIXEL_WHITE[:3] + (200,), width=1)
        composite_layer(canvas, upscale_layer(layer, pixel, canvas.size))

    def _draw(self, canvas, time):
        swing = math.sin(math.pi * (time - self.start) / RUN_STEP_SECONDS)
        pose = RobotPose(left_arm_deg=_quantized(IDLE_LEFT_ARM_DEG - 2 + RUN_ARM_SWING_DEG * swing),
                         right_arm_deg=_quantized(IDLE_RIGHT_ARM_DEG + 2 + RUN_ARM_SWING_DEG * swing),
                         legs_deg=(_quantized(90 + RUN_LEG_SWING_DEG * swing), _quantized(90 - RUN_LEG_SWING_DEG * swing)),
                         look=1.0)
        robot = render_pixel_robot(pose, self.height, ROBOT_LOOK, self.outfit)
        center_x = self._center_x(time)
        top = self.ground_y - _snap(RUN_BOB_PX * abs(swing), self.pixel_size) - robot.height
        self._effects(canvas, time, center_x, robot)
        for distance, opacity in reversed(RUN_GHOSTS):
            paste_rgba(canvas, multiply_alpha(robot, opacity), center_x - distance - robot.width / 2, top)
        paste_rgba(canvas, robot, center_x - robot.width / 2, top)


class StopwatchSpin(Overlay):
    """Cronómetro pixel cuya aguja gira cada vez más rápido (hacer más en menos tiempo), con estela, temblor y
    rayitas de movimiento. Va al costado de la cabeza: si la tapa, el render lo corre hacia el costado
    (avoid_face=False lo deja donde está)."""
    layout_label = "cronómetro"
    layout_scene = "cronometro"

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero (para la zona segura)."""
        self.center = (self.center[0] + delta_x, self.center[1] + delta_y)

    def __init__(self, start, end, center, pixel_size=8, turns_per_second=(1.2, 5.0), avoid_face=True):
        super().__init__(start, end)
        self.center = center
        self.pixel_size = int(pixel_size)
        self.turns_per_second = turns_per_second
        self.avoids_face = bool(avoid_face)

    def turns(self, elapsed):
        """Vueltas acumuladas con una velocidad que sube de forma pareja de la lenta a la rápida."""
        slow, fast = self.turns_per_second
        duration = max(1e-6, self.end - self.start)
        return slow * elapsed + (fast - slow) * elapsed ** 2 / (2 * duration)

    def _draw(self, canvas, time):
        pixel = max(0, round(self.pixel_size * self._presence(time)))
        if pixel <= 0:
            return
        elapsed = time - self.start
        slow, fast = self.turns_per_second
        speed = lerp(slow, fast, clamp01(elapsed / max(1e-6, self.end - self.start)))
        watch, (center_x, center_y) = make_pixel_stopwatch((360 * self.turns(elapsed)) % 360,
                                                           min(STOPWATCH_MAX_SWEEP_DEG, STOPWATCH_SWEEP_PER_TURN_DEG * speed),
                                                           pixel)
        shake = pixel if math.sin(2 * math.pi * STOPWATCH_SHAKE_HZ * elapsed) > 0 else -pixel
        if elapsed < 0.2:
            shake = 0
        paste_rgba(canvas, watch, self.center[0] - center_x + shake, self.center[1] - center_y)
        if elapsed > 0.15 and int(elapsed / 0.07) % 2 == 0:
            layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(layer)
            for offset_x, offset_y in STOPWATCH_MOTION_MARKS:
                x = _snap(self.center[0] + offset_x * pixel, pixel)
                y = _snap(self.center[1] + offset_y * pixel, pixel)
                draw.rectangle((x, y, x + pixel - 1, y + 3 * pixel - 1), fill=PIXEL_WHITE)
            composite_layer(canvas, layer)


class LevelUpBurst(Overlay):
    """«Level up» en pixel art: una barra de experiencia por bloques que se llena y, al llegar, estalla en
    «LEVEL UP!» con estrellitas y un anillo.

    Con step_times, la barra sube de a saltos (uno por palabra, con un «+XP» que flota) hasta level_time.
    """
    layout_label = "barra de XP y «LEVEL UP!»"
    layout_scene = "level_up"

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero (para la zona segura)."""
        self.center = (self.center[0] + delta_x, self.center[1] + delta_y)

    def __init__(self, start, level_time, end, center, pixel_size=8, title_pixel_size=12, step_times=()):
        super().__init__(start, end)
        self.level_time = level_time
        self.center = center
        self.pixel_size = int(pixel_size)
        self.title_pixel_size = int(title_pixel_size)
        self.step_times = tuple(step_times)
        self.star_angles = np.random.default_rng(11).uniform(0, 2 * math.pi, STAR_COUNT)
        self.star_speeds = np.random.default_rng(12).uniform(0.6, 1.0, STAR_COUNT)

    def _step_targets(self):
        count = len(self.step_times)
        return [lerp(XP_START_RATIO, XP_BEFORE_LEVEL_RATIO, (index + 1) / count) for index in range(count)]

    def fill_ratio(self, time):
        """Qué parte de la barra está llena (0 a 1) en ese momento."""
        if not self.step_times:
            return lerp(0.35, 1.0, clamp01((time - self.start) / max(1e-6, self.level_time - self.start)))
        ratio = previous = XP_START_RATIO
        for moment, target in zip(list(self.step_times) + [self.level_time], self._step_targets() + [1.0]):
            if time < moment:
                break
            ratio = lerp(previous, target, ease_out_cubic(clamp01((time - moment) / XP_STEP_SECONDS)))
            previous = target
        return ratio

    def _bar_box(self, pixel):
        """Caja de la barra en el lienzo (izquierda, arriba, derecha, abajo)."""
        width, height = XP_BAR_CELLS[0] * pixel, XP_BAR_CELLS[1] * pixel
        left = _snap(self.center[0] - width / 2, pixel)
        top = _snap(self.center[1] - height / 2, pixel)
        return left, top, left + width, top + height

    def _bar(self, canvas, time):
        pixel = max(0, round(self.pixel_size * self._presence(time)))
        if pixel <= 0:
            return
        left, top, right, bottom = self._bar_box(pixel)
        layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        draw.rectangle((left - pixel, top - pixel, right + pixel - 1, bottom + pixel - 1), fill=PIXEL_INK)
        draw.rectangle((left, top, right - 1, bottom - 1), fill=(12, 14, 20, 220))
        glint = max(1, pixel // DETAIL)
        draw.line((left, top, right-1, top), fill=(103, 111, 135, 255), width=glint)
        inner_cells = XP_BAR_CELLS[0] - 2
        filled = round(inner_cells * self.fill_ratio(time))
        flash = 0 <= self.level_time - time < 0.08
        for cell in range(filled):
            x = left + (cell + 1) * pixel
            if (cell + 1) % XP_SEGMENT_CELLS == 0:
                continue
            color = PIXEL_WHITE if flash else PIXEL_YELLOW
            draw.rectangle((x, top + pixel, x + pixel - 1, bottom - pixel - 1), fill=color)
            draw.rectangle((x, top + pixel, x + pixel - 1, top + pixel + glint - 1), fill=PIXEL_WHITE if flash else PIXEL_YELLOW_LIGHT)
        composite_layer(canvas, layer)
        label = make_pixel_text(XP_LABEL, pixel, PIXEL_WHITE)
        paste_rgba(canvas, label, left - label.width - 2 * pixel, top + (bottom - top - label.height) / 2)
        self._xp_popups(canvas, time, pixel)

    def _xp_popups(self, canvas, time, pixel):
        """«+XP» que sale de la punta de la barra en cada salto y sube mientras se desvanece."""
        left, top, right, _ = self._bar_box(pixel)
        label = make_pixel_text(XP_TEXT, max(2, pixel * 3 // 4))
        for moment, target in zip(self.step_times, self._step_targets()):
            progress = (time - moment) / XP_POPUP_SECONDS
            if not 0 <= progress < 1:
                continue
            x = left + (right - left) * target
            y = _snap(top - label.height - pixel - XP_POPUP_RISE_CELLS * pixel * ease_out_cubic(progress), pixel)
            paste_rgba(canvas, multiply_alpha(label, 1 - progress ** 2), x - label.width / 2, y)

    def _burst(self, canvas, time):
        since = time - self.level_time
        if since < 0:
            return
        pixel = self.pixel_size
        layer = pixel_layer(canvas.size, pixel)
        draw = ImageDraw.Draw(layer)
        ring = clamp01(since / 0.45)
        radius = lerp(6, 40, ease_out_cubic(ring))
        center_x, center_y = self.center[0] / pixel, self.center[1] / pixel
        draw.ellipse((center_x - radius, center_y - radius, center_x + radius, center_y + radius),
                     outline=PIXEL_YELLOW[:3] + (int(255 * (1 - ring)),), width=1)
        composite_layer(canvas, upscale_layer(layer, pixel, canvas.size))
        stars = clamp01(since / 0.6)
        star = make_pixel_star(max(2, round(pixel * (1 - 0.4 * stars))))
        for angle, speed in zip(self.star_angles, self.star_speeds):
            distance = 340 * speed * ease_out_cubic(stars)
            x = _snap(self.center[0] + math.cos(angle) * distance, pixel)
            y = _snap(self.center[1] + math.sin(angle) * distance - 60 * stars, pixel)
            paste_rgba(canvas, multiply_alpha(star, 1 - stars), x - star.width / 2, y - star.height / 2)

    def _title(self, canvas, time):
        since = time - self.level_time
        if since < 0:
            return
        pixel = max(0, round(self.title_pixel_size * spring_pop(since, LEVEL_TITLE_POP_SECONDS) * self._presence(time)))
        if pixel <= 0:
            return
        title = make_pixel_text(LEVEL_TEXT, pixel, LEVEL_TITLE_COLOR)
        bottom = self.center[1] - LEVEL_TITLE_GAP_CELLS * self.pixel_size + title.height / 2
        with lettering(LEVEL_TITLE_LAYOUT_SUFFIX, f"letras «{LEVEL_TEXT}»", LEVEL_TITLE_LOOK):
            paste_rgba(canvas, title, self.center[0] - title.width / 2, bottom - title.height)

    def _draw(self, canvas, time):
        if time < self.level_time:
            self._bar(canvas, time)
        self._burst(canvas, time)
        self._title(canvas, time)


def _paste_scaled(canvas, image, scale, anchor_x, anchor_bottom):
    """Pega una imagen escalada con sus pies (borde de abajo, centro) en el punto dado."""
    if scale <= 0.02:
        return
    if abs(scale - 1) > 0.01:
        image = image.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))), Image.Resampling.BILINEAR)
    paste_rgba(canvas, image, anchor_x - image.width / 2, anchor_bottom - image.height)


class FollowTap(Overlay):
    """Botón azul «Seguir» (el de Instagram) con tu usuario arriba: aparece, la manito pixel lo toca y pasa a
    «Siguiendo»."""
    layout_label = "botón «Seguir» con manito"
    layout_scene = "boton_seguir"

    def translate(self, delta_x, delta_y):
        """Corre el gráfico entero (para la zona segura)."""
        self.center = (self.center[0] + delta_x, self.center[1] + delta_y)

    def __init__(self, start, tap_time, end, center, handle, size=(560, 140), hand_height=230):
        super().__init__(start, end)
        self.tap_time = tap_time
        self.center = center
        self.handle = handle
        self.size = size
        self.hand_height = hand_height

    def _handle_label(self, canvas, time):
        presence = clamp01((time - self.start) / POP_SECONDS)
        font = load_font(FONT_GROTESK, 62)
        width = int(font.getlength(self.handle)) + 40
        label = Image.new("RGBA", (width, 110), (0, 0, 0, 0))
        draw = ImageDraw.Draw(label)
        draw.text((20, 18), self.handle, font=font, fill=(0, 0, 0, 255))
        shadow = label.filter(ImageFilter.GaussianBlur(8))
        label = Image.new("RGBA", shadow.size, (0, 0, 0, 0))
        label.alpha_composite(shadow)
        ImageDraw.Draw(label).text((20, 18), self.handle, font=font, fill=WHITE + (255,))
        label = multiply_alpha(label, presence)
        paste_rgba(canvas, label, self.center[0] - label.width / 2,
                   self.center[1] - self.size[1] / 2 - 130 + 20 * (1 - ease_out_cubic(presence)))

    def layout_window(self):
        """Para la zona segura cuenta desde que la manito llega al botón (antes viene subiendo desde abajo)."""
        return self.tap_time, self.end

    def _draw(self, canvas, time):
        self._handle_label(canvas, time)
        pressed = self.tap_time <= time < self.tap_time + 0.08
        following = time >= self.tap_time + 0.08
        button = make_follow_button(self.size[0], self.size[1], following=following, pressed=pressed)
        scale = self._presence(time) * (0.95 if pressed else 1.0)
        if following:
            scale *= lerp(1.06, 1.0, ease_out_cubic(clamp01((time - self.tap_time - 0.08) / 0.2)))
        _paste_scaled(canvas, button, scale, self.center[0], self.center[1] + button.height / 2)
        self._hand(canvas, time)

    def _hand(self, canvas, time):
        start, leave_end = self.tap_time - 0.42, self.tap_time + 0.5
        if not start <= time <= leave_end:
            return
        hand, (tip_x, tip_y) = make_pixel_hand(self.hand_height)
        target = (self.center[0] + 90, self.center[1] + 20)
        if time < self.tap_time:
            progress = ease_out_cubic((time - start) / (self.tap_time - start))
            x, y = lerp(target[0] + 300, target[0], progress), lerp(target[1] + 560, target[1], progress)
            opacity = 1.0
        else:
            progress = (time - self.tap_time) / (leave_end - self.tap_time)
            x, y = target[0] + 70 * progress, target[1] + 120 * progress
            opacity = 1 - max(0.0, progress - 0.5) * 2
        if 0 <= time - self.tap_time < 0.3:
            pixel = max(2, round(self.hand_height / 20))
            layer = pixel_layer(canvas.size, pixel)
            progress = (time - self.tap_time) / 0.3
            radius = (20 + 110 * ease_out_cubic(progress)) / pixel
            center_x, center_y = target[0] / pixel, target[1] / pixel
            ImageDraw.Draw(layer).ellipse((center_x - radius, center_y - radius, center_x + radius, center_y + radius),
                                          outline=PIXEL_WHITE[:3] + (int(230 * (1 - progress)),), width=1)
            composite_layer(canvas, upscale_layer(layer, pixel, canvas.size))
        paste_rgba(canvas, multiply_alpha(hand, opacity), x - tip_x, y - tip_y)
