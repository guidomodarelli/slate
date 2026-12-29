"""Dónde dibuja el motor cada texto y cada gráfico, cuadro por cuadro: el layout del reel (<reel>.layout.json).

El verificador lo usa para controlar que nada se salga del cuadro, caiga en las zonas de Instagram, se encime con
otro texto o tape la cara. Contrato (el mismo que lee verification/; el sufijo, el esquema, los tipos y los grosores
están en verification/reel_contracts.py):
    {"schema": "slate.reel_layout/2", "size": [1080, 1920], "fps": 25, "frame_count": N,
     "camera_motion": true, "transition_times": [2.4], "video_sha256": "…",
     "elements": [{"id": "text-0001", "kind": "text", "label": "PROFESIÓN", "boxes": [[cuadro, x0, y0, x1, y1], …]}, …]}
kind es text, graphic o face. Cada caja es la de tinta (los píxeles que de verdad se pintan, con alfa ≥ 50 %), en
píxeles del cuadro de salida, enteros, x1/y1 exclusivos y sin recortar al cuadro. Los textos van de a una palabra
(text-0001-03 es la tercera palabra del bloque 1): así se controlan también los huecos entre palabras. Dos claves
opcionales: "behind_person": true en los textos que van detrás de la persona (la persona los tapa: no cuentan como
texto sobre la cara) y "scene": "<nombre>" en los gráficos que forman una escena (level up, cronómetro…), para avisar
si una escena se repite o dura muy poco. Los textos de detrás llevan además "visible": [[cuadro, fracción], …], la parte
de su tinta que la persona no tapa en cada cuadro (chequeo «Legible»). Si el mismo texto de la capa de atrás pasa por una escena sin máscara (va encima de la persona), ahí es otro elemento, sin
"behind_person" y con "unmasked_of": el id de su versión de detrás (para el chequeo «Legible», esos cuadros se leen).
Cada palabra dice además cómo es su letra: "weight" (heavy, bold o regular: el grosor de su tipografía) y "accent": true
si es de color (amarillo, rojo…; no blanco ni gris). Con eso y el alto de su caja, el verificador sabe si se distingue
de la interfaz de Instagram en la zona de precaución de arriba. La cara lleva además "eyes": [[cuadro, x, y], …], el
punto de los ojos que usó el motor (enteros, en píxeles del cuadro de salida): la hoja de cuadros lo marca. Las letras que
un gráfico dibuja (el «LEVEL UP!» pixel) van aparte, como otro gráfico con "letters": true, "weight" y "accent": en la
zona de precaución se juzgan como un texto (lettering(), dentro del dibujo del gráfico).

Cómo se registra: mientras el render dibuja un elemento (`with recorder.element(...)`), cada pegado sobre el cuadro
(motion.paste_rgba y composite_layer) le avisa al registrador activo, que suma la caja de tinta de lo pegado. Lo que
se pega sobre otras imágenes (una etiqueta que se arma, la pantalla del celular) no cuenta: solo lo que va al cuadro.
Los gráficos que dibujan las escenas encima de su fondo (el robotito y los objetos de la escena «sistema», las
tarjetas, el celular, la carpeta) los dice la escena (Scene.layout_parts) y el render los suma con add_box, como la
cara. La misma cuenta sirve para avisar antes de dibujar (safe_layout.warn_about_scenes).
"""
import json
import os
import re
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np

import kinetic_paths  # noqa: F401  (suma verification/, donde está el contrato del layout)
# Los tipos de elemento se re-exportan: render.py, scenes.py y overlays.py los toman de acá (KIND_FACE no se usa acá)
from reel_contracts import video_digest
from reel_contracts import LAYOUT_BLENDER_KEY, LAYOUT_SECONDARY_FACE, LAYOUT_UNSTABLE, TRANSITIONS, VIDEO_DIGEST
from reel_contracts import (KIND_FACE, KIND_GRAPHIC, KIND_TEXT, LAYOUT_CAMERA_KEY, LAYOUT_HYPERFRAMES, LAYOUT_EYES_KEY, LAYOUT_LETTERS_KEY,  # noqa: F401
                            LAYOUT_SCHEMA, LAYOUT_SILENT_KEY, LAYOUT_SUFFIX, companion_path)

INK_ALPHA_THRESHOLD = 128
_INK_TABLE = [0] * INK_ALPHA_THRESHOLD + [255] * (256 - INK_ALPHA_THRESHOLD)
OCCLUDER_LEVEL = 128          # la máscara de la persona tapa donde vale 50 % o más
VISIBLE_DECIMALS = 3
TEMPORARY_SUFFIX = ".tmp"
_active = None


def ink_box(image):
    """Caja (x0, y0, x1, y1) de los píxeles con alfa ≥ 50 %, o None si no pinta nada."""
    if image.mode != "RGBA":
        return (0, 0, image.width, image.height)
    # The threshold runs only over what is painted at all, almost always a small part of the canvas.
    painted = image.getbbox()
    if painted is None:
        return None
    box = image.crop(painted).getchannel("A").point(_INK_TABLE).getbbox()
    left, top = painted[:2]
    return (left + box[0], top + box[1], left + box[2], top + box[3]) if box else None


def wipe(canvas):
    """Leave a measuring canvas transparent again: much faster than asking for another one."""
    painted = canvas.getbbox(alpha_only=False)
    if painted:
        canvas.paste((0, 0, 0, 0), painted)


def placed_ink_box(image, left, top):
    """La caja de tinta de image pegada con su esquina en (left, top) del cuadro, redondeada como la pega
    motion.paste_rgba y sin recortar al cuadro; None si no pinta nada."""
    box = ink_box(image)
    if box is None:
        return None
    left, top = int(round(left)), int(round(top))
    return (left + box[0], top + box[1], left + box[2], top + box[3])


def paints_ink(opacity):
    """¿Una imagen opaca con esa opacidad (motion.multiply_alpha) todavía pinta tinta (alfa ≥ 50 %)?"""
    return int(255 * opacity) >= INK_ALPHA_THRESHOLD


def note_paste(canvas, image, left, top):
    """Lo llama paste_rgba: si hay un registrador activo y se pega sobre el cuadro que está dibujando, suma la caja."""
    if _active is not None:
        _active.paste(canvas, image, left, top)


@dataclass(frozen=True)
class LetterLook:
    """Cómo son unas letras que se dibujan como gráfico: de color (accent) o blancas, y su grosor (LAYOUT_WEIGHTS)."""
    accent: bool
    weight: str


@contextmanager
def lettering(suffix, label, look):
    """Lo usa un gráfico al pegar sus letras (el «LEVEL UP!»): si se está registrando el layout, van aparte, como otro
    gráfico (<id del gráfico>-<suffix>) que dice que son letras, con su color y su grosor. Sin un gráfico en curso, no
    hace nada."""
    if _active is None or _active._current is None:
        yield
        return
    with _active.letters_part(suffix, label, look):
        yield


@contextmanager
def word_part(number, label, accent=False, weight=None, *, stable=True):
    """Lo usa el bloque de texto al dibujar cada palabra: si se está registrando el layout, cada una tiene su caja (y
    dice si es de color y el grosor de su letra)."""
    if _active is None:
        yield
        return
    with _active.part(number, label, accent, weight):
        if not stable and _active._current is not None:
            _active.elements[_active._current].setdefault(LAYOUT_UNSTABLE, []).append([_active.frame])
        yield


def record_volume(name):
    """Register only a rendered resource, including Blender frames reused from the cache."""
    if _active is not None and _active.frame is not None:
        _active.blender.setdefault(name, set()).add(_active.frame)


def active_recorder():
    """El registrador del render en curso, o None (cuadros sueltos, pruebas)."""
    return _active


@contextmanager
def collect_pastes(target):
    """Junta en una lista las cajas de tinta de lo que se pegue sobre target (una tarjeta, una pantalla), en
    coordenadas de target: para registrar el texto que una escena dibuja adentro de otra imagen."""
    boxes = []
    if _active is None:
        yield boxes
        return
    entry = (target, boxes)
    _active._collectors.append(entry)
    try:
        yield boxes
    finally:
        _active._collectors.remove(entry)


def composite_layer(canvas, layer):
    """canvas.alpha_composite(layer) para capas del tamaño del cuadro (el pixel art), avisándole al registrador."""
    note_paste(canvas, layer, 0, 0)
    canvas.alpha_composite(layer)


def _kebab(name):
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


class LayoutRecorder:
    """Junta las cajas de cada elemento en cada cuadro y las escribe con el contrato de arriba."""

    def __init__(self, size, fps):
        self.size = tuple(size)
        self.fps = fps
        self.elements = {}
        self.order = []
        self.frame = None
        self._target = None
        self._current = None
        self._unmasked_of = None   # el id de detrás del elemento que se está dibujando, si acá va encima
        self._pending = {}
        self._pending_visible = {}
        self._pending_eyes = {}
        self._occluder = None
        self._collectors = []
        self.first_transforms = {}
        self.camera_motion = False
        self.blender = {}

    def record_camera(self, transform, track="footage"):
        """Compare transforms in the same coordinate system. A cut to a static map is not a pan."""
        first = self.first_transforms.setdefault(track, transform)
        if transform != first:
            self.camera_motion = True

    def __enter__(self):
        global _active
        if _active is not None:
            raise RuntimeError("layout_record.LayoutRecorder: ya hay un registrador activo (¿dos renders a la vez?)")
        _active = self
        return self

    def __exit__(self, *exception):
        global _active
        _active = None
        return False

    def begin_frame(self, frame_index):
        self._flush()
        self.frame = frame_index

    def _register(self, element_id, kind, label, behind_person=False, scene=None, unmasked_of=None, accent=False,
                  weight=None, letters=False):
        """Da de alta el elemento o, si ya estaba, le suma lo que ahora se sabe de él. Un mismo id puede llegar primero
        sin un dato y después con él: por ejemplo, una palabra que se registró en otro proceso antes de pasar por una
        escena sin máscara. Antes se quedaba con lo primero que llegaba y el layout dependía del orden."""
        entry = self.elements.get(element_id)
        if entry is None:
            entry = {"id": element_id, "kind": kind, "label": label, "boxes": []}
            self.elements[element_id] = entry
            self.order.append(element_id)
        if behind_person and not entry.get("behind_person"):
            entry["behind_person"] = True
            entry.setdefault("visible", [])
        if scene and not entry.get("scene"):
            entry["scene"] = scene
        if unmasked_of:
            entry["unmasked_of"] = unmasked_of
        if accent:
            entry["accent"] = True
        if weight:
            entry["weight"] = weight
        if letters:
            entry[LAYOUT_LETTERS_KEY] = True

    @contextmanager
    def occluded_by(self, mask):
        """Mientras se dibujan los textos de detrás: la máscara de la persona (L, 255 = persona) que los tapa."""
        self._occluder = None if mask is None else np.asarray(mask) >= OCCLUDER_LEVEL
        try:
            yield
        finally:
            self._occluder = None

    @contextmanager
    def element(self, element_id, kind, label, target, behind_person=False, scene=None, unmasked_of=None):
        """Lo que se dibuje adentro sobre target (el cuadro) cuenta como este elemento en el cuadro actual.
        unmasked_of: el id del mismo texto cuando va detrás de la persona, si acá va encima (escena sin máscara)."""
        self._register(element_id, kind, label, behind_person, scene, unmasked_of)
        previous = (self._current, self._target, self._unmasked_of)
        self._current, self._target, self._unmasked_of = element_id, target, unmasked_of
        try:
            yield
        finally:
            self._current, self._target, self._unmasked_of = previous

    @contextmanager
    def part(self, number, label, accent=False, weight=None):
        """Una parte del elemento actual con su propia caja (cada palabra de un bloque de texto). Si el elemento va
        encima en una escena sin máscara, la parte dice de qué palabra de detrás es (unmasked_of): sale del dibujo en
        curso, no de lo guardado, porque el mismo bloque dibuja en el mismo cuadro sus palabras de adelante (sin
        unmasked_of) y las de detrás que van encima (con)."""
        if self._current is None:
            yield
            return
        parent = self.elements[self._current]
        part_id = f"{self._current}-{number:02d}"
        unmasked_of = f"{self._unmasked_of}-{number:02d}" if self._unmasked_of else None
        self._register(part_id, parent["kind"], label, parent.get("behind_person", False), parent.get("scene"),
                       unmasked_of, accent, weight)
        previous = self._current
        self._current = part_id
        try:
            yield
        finally:
            self._current = previous

    @contextmanager
    def letters_part(self, suffix, label, look):
        """Las letras del gráfico actual, aparte: otro gráfico con «letters», su color y su grosor (y la escena del
        gráfico, si forma una). Lo que se pegue adentro cuenta solo para las letras."""
        parent = self.elements[self._current]
        part_id = f"{self._current}-{suffix}"
        self._register(part_id, KIND_GRAPHIC, label, scene=parent.get("scene"), accent=look.accent,
                       weight=look.weight, letters=True)
        previous = self._current
        self._current = part_id
        try:
            yield
        finally:
            self._current = previous

    def merge(self, elements):
        """Suma las cajas que registró otro proceso (el render en paralelo) para los mismos elementos."""
        for element in elements:
            self._register(element["id"], element["kind"], element["label"], element.get("behind_person", False),
                           element.get("scene"), element.get("unmasked_of"), element.get("accent", False),
                           element.get("weight"), element.get(LAYOUT_LETTERS_KEY, False))
            self.elements[element["id"]]["boxes"].extend(element["boxes"])
            if "visible" in element:
                self.elements[element["id"]]["visible"].extend(element["visible"])
            for key in (LAYOUT_EYES_KEY, LAYOUT_SECONDARY_FACE, LAYOUT_UNSTABLE):
                if key in element:
                    self.elements[element["id"]].setdefault(key, []).extend(element[key])

    def add_box(self, element_id, kind, label, box, look=None, *, scene=None):
        """Una caja calculada aparte (por ejemplo, la cara). Con look (LetterLook), el elemento son letras."""
        if look is not None:
            self._register(element_id, kind, label, accent=look.accent, weight=look.weight, letters=True)
        with self.element(element_id, kind, label, target=None, scene=scene):
            self._union(box)

    def mark_secondary_face(self, element_id):
        """Keep the face for overlap checks but exclude insets from the speaker's camera scale."""
        self.elements[element_id].setdefault(LAYOUT_SECONDARY_FACE, []).append([self.frame])

    def add_eye_point(self, element_id, point):
        """El punto de los ojos que usó el motor en el cuadro actual, en el elemento de la cara (ya registrado con
        add_box). None no anota nada (una escena sin persona a cámara)."""
        if point is None:
            return
        self._pending_eyes[element_id] = [int(round(value)) for value in point]

    def paste(self, canvas, image, left, top):
        collecting = [boxes for target, boxes in self._collectors if target is canvas]
        if not collecting and (self._current is None or canvas is not self._target):
            return
        box = placed_ink_box(image, left, top)
        if box is None:
            return
        left, top = int(round(left)), int(round(top))
        for boxes in collecting:
            boxes.append(box)
        if self._current is not None and canvas is self._target:
            self._union(box)
            if self.elements[self._current].get("behind_person"):
                self._count_visible(image, left, top)

    def _count_visible(self, image, left, top):
        """Cuánta tinta de lo pegado queda a la vista (lo que está adentro del cuadro y no tapa la persona)."""
        ink = np.asarray(image.getchannel("A")) >= INK_ALPHA_THRESHOLD
        height, width = ink.shape
        frame_height, frame_width = self.size[1], self.size[0]
        x0, y0 = max(0, left), max(0, top)
        x1, y1 = min(frame_width, left + width), min(frame_height, top + height)
        if x1 <= x0 or y1 <= y0:
            return
        inside = ink[y0 - top:y1 - top, x0 - left:x1 - left]
        covered = 0 if self._occluder is None else int((inside & self._occluder[y0:y1, x0:x1]).sum())
        total = int(inside.sum())
        seen, counted = self._pending_visible.get(self._current, (0, 0))
        self._pending_visible[self._current] = (seen + total - covered, counted + total)

    def _union(self, box):
        current = self._pending.get(self._current)
        x0, y0, x1, y1 = (int(round(value)) for value in box)
        if current is None:
            self._pending[self._current] = [x0, y0, x1, y1]
        else:
            self._pending[self._current] = [min(current[0], x0), min(current[1], y0), max(current[2], x1),
                                            max(current[3], y1)]

    def _flush(self):
        for element_id, box in self._pending.items():
            self.elements[element_id]["boxes"].append([self.frame] + box)
        for element_id, (seen, counted) in self._pending_visible.items():
            if counted:
                self.elements[element_id]["visible"].append([self.frame, round(seen / counted, VISIBLE_DECIMALS)])
        for element_id, point in self._pending_eyes.items():
            self.elements[element_id].setdefault(LAYOUT_EYES_KEY, []).append([self.frame] + point)
        self._pending = {}
        self._pending_visible = {}
        self._pending_eyes = {}

    def as_dict(self, frame_count):
        """El layout con el contrato de arriba. Los elementos van ordenados por id: así el archivo es el mismo se dibuje
        en un proceso o en varios (cada proceso registra los elementos en otro orden)."""
        self._flush()
        elements = [self.elements[element_id] for element_id in sorted(self.order) if self.elements[element_id]["boxes"]]
        for element in elements:
            element["boxes"].sort()
            element.get("visible", []).sort()
            element.get(LAYOUT_EYES_KEY, []).sort()
            element.get(LAYOUT_SECONDARY_FACE, []).sort()
            # Include nominal frames below the ink threshold during a fade.
            element.get(LAYOUT_UNSTABLE, []).sort()
        return {"schema": LAYOUT_SCHEMA, "size": list(self.size), "fps": self.fps, "frame_count": frame_count,
                LAYOUT_BLENDER_KEY: {name: sorted(frames) for name, frames in self.blender.items()},
                LAYOUT_CAMERA_KEY: self.camera_motion, TRANSITIONS: [], "elements": elements}

    def write(self, reel_path, frame_count, *, transitions=None, silent_text=False, hyperframes=False):
        """Bind a finished layout to its MP4. Frame previews have no export or transition timeline."""
        path = companion_path(reel_path, LAYOUT_SUFFIX)
        temporary = path + TEMPORARY_SUFFIX
        with open(temporary, "w", encoding="utf-8") as layout_file:
            data = self.as_dict(frame_count)
            if transitions is not None:
                data[LAYOUT_HYPERFRAMES] = hyperframes
                data[VIDEO_DIGEST] = video_digest(reel_path)
                data[TRANSITIONS] = sorted(set(transitions))
            if silent_text:
                data[LAYOUT_SILENT_KEY] = True
            json.dump(data, layout_file, ensure_ascii=False, separators=(",", ":"))
        os.replace(temporary, path)
        return path


def element_identity(element, index):
    """(id, kind, label, scene) de un bloque de texto o de un gráfico del plan, para el layout."""
    label = getattr(element, "layout_label", None)
    label = label() if callable(label) else label
    if getattr(element, "LAYOUT_KIND", KIND_TEXT) == KIND_TEXT:
        return f"text-{index:04d}", KIND_TEXT, label or "texto", None
    return (f"{_kebab(type(element).__name__)}-{index:04d}", KIND_GRAPHIC, label or type(element).__name__,
            getattr(element, "layout_scene", None))
