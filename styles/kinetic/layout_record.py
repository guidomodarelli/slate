"""Dónde dibuja el motor cada texto y cada gráfico, cuadro por cuadro: el layout del reel (<reel>.layout.json).

El verificador lo usa para controlar que nada se salga del cuadro, caiga en las zonas de Instagram, se encime con
otro texto o tape la cara. Contrato (el mismo que lee verification/):
    {"schema": "slate.reel_layout/1", "size": [1080, 1920], "fps": 25, "frame_count": N,
     "elements": [{"id": "text-0001", "kind": "text", "label": "PROFESIÓN", "boxes": [[cuadro, x0, y0, x1, y1], …]}, …]}
kind es text, graphic o face. Cada caja es la de tinta (los píxeles que de verdad se pintan, con alfa ≥ 50 %), en
píxeles del cuadro de salida, enteros, x1/y1 exclusivos y sin recortar al cuadro. Los textos van de a una palabra
(text-0001-03 es la tercera palabra del bloque 1): así se controlan también los huecos entre palabras. Dos claves
opcionales: "behind_person": true en los textos que van detrás de la persona (la persona los tapa: no cuentan como
texto sobre la cara) y "scene": "<nombre>" en los gráficos que forman una escena (level up, cronómetro…), para avisar
si una escena se repite o dura muy poco.

Cómo se registra: mientras el render dibuja un elemento (`with recorder.element(...)`), cada pegado sobre el cuadro
(motion.paste_rgba y composite_layer) le avisa al registrador activo, que suma la caja de tinta de lo pegado. Lo que
se pega sobre otras imágenes (una etiqueta que se arma, la pantalla del celular) no cuenta: solo lo que va al cuadro.
"""
import json
import os
import re
from contextlib import contextmanager

LAYOUT_SCHEMA = "slate.reel_layout/1"
LAYOUT_SUFFIX = ".layout.json"
KIND_TEXT, KIND_GRAPHIC, KIND_FACE = "text", "graphic", "face"
INK_ALPHA_THRESHOLD = 128
_INK_TABLE = [0] * INK_ALPHA_THRESHOLD + [255] * (256 - INK_ALPHA_THRESHOLD)
TEMPORARY_SUFFIX = ".tmp"
_active = None


def ink_box(image):
    """Caja (x0, y0, x1, y1) de los píxeles con alfa ≥ 50 %, o None si no pinta nada."""
    if image.mode != "RGBA":
        return (0, 0, image.width, image.height)
    return image.getchannel("A").point(_INK_TABLE).getbbox()


def note_paste(canvas, image, left, top):
    """Lo llama paste_rgba: si hay un registrador activo y se pega sobre el cuadro que está dibujando, suma la caja."""
    if _active is not None:
        _active.paste(canvas, image, left, top)


@contextmanager
def word_part(number, label):
    """Lo usa el bloque de texto al dibujar cada palabra: si se está registrando el layout, cada una tiene su caja."""
    if _active is None:
        yield
        return
    with _active.part(number, label):
        yield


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
        self._pending = {}
        self._collectors = []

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

    def _register(self, element_id, kind, label, behind_person=False, scene=None):
        if element_id not in self.elements:
            entry = {"id": element_id, "kind": kind, "label": label, "boxes": []}
            if behind_person:
                entry["behind_person"] = True
            if scene:
                entry["scene"] = scene
            self.elements[element_id] = entry
            self.order.append(element_id)

    @contextmanager
    def element(self, element_id, kind, label, target, behind_person=False, scene=None):
        """Lo que se dibuje adentro sobre target (el cuadro) cuenta como este elemento en el cuadro actual."""
        self._register(element_id, kind, label, behind_person, scene)
        previous = (self._current, self._target)
        self._current, self._target = element_id, target
        try:
            yield
        finally:
            self._current, self._target = previous

    @contextmanager
    def part(self, number, label):
        """Una parte del elemento actual con su propia caja (cada palabra de un bloque de texto)."""
        if self._current is None:
            yield
            return
        parent = self.elements[self._current]
        part_id = f"{self._current}-{number:02d}"
        self._register(part_id, parent["kind"], label, parent.get("behind_person", False), parent.get("scene"))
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
                           element.get("scene"))
            self.elements[element["id"]]["boxes"].extend(element["boxes"])

    def add_box(self, element_id, kind, label, box):
        """Una caja calculada aparte (por ejemplo, la cara)."""
        with self.element(element_id, kind, label, target=None):
            self._union(box)

    def paste(self, canvas, image, left, top):
        collecting = [boxes for target, boxes in self._collectors if target is canvas]
        if not collecting and (self._current is None or canvas is not self._target):
            return
        box = ink_box(image)
        if box is None:
            return
        x0, y0, x1, y1 = box
        left, top = int(round(left)), int(round(top))
        box = (left + x0, top + y0, left + x1, top + y1)
        for boxes in collecting:
            boxes.append(box)
        if self._current is not None and canvas is self._target:
            self._union(box)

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
        self._pending = {}

    def as_dict(self, frame_count):
        """El layout con el contrato de arriba. Los elementos van ordenados por id: así el archivo es el mismo se dibuje
        en un proceso o en varios (cada proceso registra los elementos en otro orden)."""
        self._flush()
        elements = [self.elements[element_id] for element_id in sorted(self.order) if self.elements[element_id]["boxes"]]
        for element in elements:
            element["boxes"].sort()
        return {"schema": LAYOUT_SCHEMA, "size": list(self.size), "fps": self.fps, "frame_count": frame_count,
                "elements": elements}

    def write(self, reel_path, frame_count):
        """Escribe <reel>.layout.json al lado del reel (a un temporal y después lo renombra)."""
        path = os.path.splitext(reel_path)[0] + LAYOUT_SUFFIX
        temporary = path + TEMPORARY_SUFFIX
        with open(temporary, "w", encoding="utf-8") as layout_file:
            json.dump(self.as_dict(frame_count), layout_file, ensure_ascii=False, separators=(",", ":"))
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
