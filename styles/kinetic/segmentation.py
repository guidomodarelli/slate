"""Máscara de la persona para poner texto «detrás de la cabeza».

Funciona con fondos de pared lisa y poco saturada (gris, blanco): la piel, el pelo y la ropa se separan por
saturación y oscuridad (_foreground). Dentro de la zona de la cabeza se rellena lo que queda debajo del borde del pelo,
así los ojos y los dientes (que son claros y poco saturados) no se confunden con la pared.

Cómo se encuentra la cabeza (desde el 27/11/2026; ver M19 en audit/improvements.json): es lo que parece persona y está
conectado con la cara, sin saltar fondo (_connected_to, desde un recuadro de piel entre los ojos y la nariz). Antes,
cada columna de la zona se rellenaba desde lo PRIMERO que parecía persona contando desde arriba, suponiendo que era el
pelo: con la persona lejos de la cámara (la cara chica, en #4), en la zona entraban el techo gris con sus juntas y el
borde techo–pared, que parecen persona (oscuros o un poco de cada), y la máscara pasaba a ser un rectángulo desde el
techo, con la pared de los costados de la cabeza incluida y algunas columnas hasta la lámpara. Los títulos «SEGUNDO» y
«TERCERO», detrás de la persona, perdían una franja de una letra en el techo, 250 px arriba de la cabeza, y como
legibility.py y el chequeo «Legible» miden con esta misma máscara, no lo veían. Ahora el techo, los cuadros colgados
lejos y la pared quedan afuera aunque parezcan persona, porque no tocan la cara. Lo que sí la toca (un cuadro colgado
pegado al pelo) sigue contando, pero el relleno de cada fila no pasa de lo más ancho de la cabeza en las filas
cercanas: la pared de abajo de ese cuadro ya no se rellena.
"""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from PIL import Image, ImageFilter

from constants import CANVAS_SIZE

SATURATION_THRESHOLD = 0.17
DARK_THRESHOLD = 0.36
MIXED_SATURATION_THRESHOLD = 0.12
MIXED_DARK_THRESHOLD = 0.46
HEAD_HALF_WIDTH_SOURCE_PX = 250
HEAD_SEARCH_ABOVE_EYES_SOURCE_PX = 520
SHOULDERS_BELOW_EYES_SOURCE_PX = 380
# Desde dónde se arma la cabeza: un recuadro que va del centro de los ojos hacia la nariz, sin llegar a los ojos (con
# la cara de lejos de #4 hay ~110 px del crudo de un ojo al otro; de cerca, ~190). Ahí siempre hay piel, que es
# saturada y parece persona; el blanco de los ojos no.
FACE_SEED_HALF_WIDTH_SOURCE_PX = 40
FACE_SEED_BELOW_EYES_SOURCE_PX = 60
# Cuántas veces, como mucho, se extiende lo conectado a lo largo de las filas y de las columnas. En #4, TUSM1096,
# IMG_4554 y EXEN6302 alcanzan de 2 a 4 (y una más para ver que ya no crece); si una forma muy enroscada no termina,
# queda lo que se alcanzó.
MAX_CONNECT_PASSES = 64
# Cada fila de la cabeza se rellena entre lo más a la izquierda y lo más a la derecha de la cabeza en las filas que
# están hasta esto más arriba o más abajo: un ojo o un brillo en el borde de la cara no dejan un hueco en la máscara.
ROW_SPAN_REACH_SOURCE_PX = 40
EDGE_SMOOTHING_COLUMNS = 9
EDGE_FEATHER_PX = 1.4
PERCENT = 100
# Franjas de pared que se miran para avisar si la máscara no va a andar
WALL_STRIP_WIDTH_SHARE = 0.08
WALL_STRIP_HEIGHT_SHARE = 0.5
MAX_CHANNEL = 255


def _foreground(analysis_frame):
    """Persona = saturado, oscuro, o un poco de cada. En enteros sobre uint8 (la misma máscara que en float, más
    rápido): saturación > umbral es (máx − mín) > umbral × máx."""
    value = analysis_frame.max(axis=2).astype(np.int32)
    spread = value - analysis_frame.min(axis=2).astype(np.int32)
    saturated = spread * PERCENT > round(SATURATION_THRESHOLD * PERCENT) * value
    dark = value * PERCENT < round(DARK_THRESHOLD * PERCENT) * MAX_CHANNEL
    mixed = ((spread * PERCENT > round(MIXED_SATURATION_THRESHOLD * PERCENT) * value)
             & (value * PERCENT < round(MIXED_DARK_THRESHOLD * PERCENT) * MAX_CHANNEL))
    cleaned = Image.fromarray((saturated | dark | mixed).astype(np.uint8) * MAX_CHANNEL).filter(ImageFilter.MedianFilter(5))
    return np.asarray(cleaned) > 127


def wall_foreground_share(analysis_frame):
    """Qué parte de la pared (franjas de los costados, en la mitad de arriba del cuadro) se confunde con la persona.
    Con una pared gris o blanca es casi nada; con una pared de color, la máscara se come el fondo y el texto «detrás
    de la cabeza» no se ve (con la pared de EXEN6302 pintada de beige, el 27 % de la pared pasaba a ser persona)."""
    foreground = _foreground(analysis_frame)
    height, width = foreground.shape
    strip, rows = max(1, int(width * WALL_STRIP_WIDTH_SHARE)), max(1, int(height * WALL_STRIP_HEIGHT_SHARE))
    return float(np.concatenate([foreground[:rows, :strip].ravel(), foreground[:rows, -strip:].ravel()]).mean())


def _smooth_edge(first_rows):
    half = EDGE_SMOOTHING_COLUMNS // 2
    padded = np.pad(first_rows, half, mode="edge")
    return np.median(sliding_window_view(padded, EDGE_SMOOTHING_COLUMNS), axis=1)


def _row_runs(foreground):
    """El número de tramo (1, 2, …) de cada píxel de foreground a lo largo de su fila, y 0 en el fondo. Un tramo son
    píxeles de foreground seguidos en la misma fila: el número es la suma acumulada de los comienzos de tramo."""
    starts = foreground.copy()
    starts[:, 1:] &= ~foreground[:, :-1]
    return np.cumsum(starts, dtype=np.int32).reshape(foreground.shape) * foreground


def _connected_to(foreground, seed):
    """Los píxeles de foreground conectados con los de seed que también son foreground: se puede ir de unos a otros
    por arriba, abajo o los costados sin pisar fondo.

    Sin recorrer píxel por píxel: cada píxel sabe en qué tramo de su fila y en qué tramo de su columna está, y en cada
    pasada se suman enteros los tramos de las filas y después los de las columnas que tocan lo alcanzado, hasta que no
    crece más (o MAX_CONNECT_PASSES veces)."""
    runs_by_axis = (_row_runs(foreground), np.ascontiguousarray(_row_runs(np.ascontiguousarray(foreground.T)).T))
    run_counts = [int(runs.max(initial=0)) + 1 for runs in runs_by_axis]
    reached = foreground & seed
    touched_before = -1
    for _ in range(MAX_CONNECT_PASSES):
        for runs, run_count in zip(runs_by_axis, run_counts):
            touched = np.zeros(run_count, bool)
            touched[runs[reached]] = True
            touched[0] = False
            reached = touched[runs]
        # Lo alcanzado solo crece: si toca los mismos tramos que en la pasada anterior, ya no crece más
        touched_now = int(np.count_nonzero(touched))
        if touched_now == touched_before:
            break
        touched_before = touched_now
    return reached


def _sliding_extreme(values, reach, extreme, fill_value):
    """El mínimo (o el máximo) de values en la ventana de reach lugares para cada lado; afuera de values cuenta
    fill_value."""
    if reach <= 0:
        return values
    padded = np.pad(values, reach, mode="constant", constant_values=fill_value)
    return extreme(sliding_window_view(padded, 2 * reach + 1), axis=1)


def _head_fill(head, fill_rows, reach_rows):
    """Lo que se rellena de las primeras fill_rows filas de la zona de la cabeza (head: lo conectado con la cara, de
    la zona de la cabeza para abajo).

    En cada columna, de lo primero de la cabeza para abajo (el borde del pelo, suavizado como siempre): así los ojos y
    los dientes, claros y poco saturados, cuentan como persona. Y en cada fila, solo entre lo más a la izquierda y lo
    más a la derecha de la cabeza en las filas que están hasta reach_rows más arriba o más abajo: así no se rellena la
    pared que queda debajo de algo pegado a la cabeza (un cuadro colgado al lado del pelo) ni la de al lado del cuello
    debajo de un pelo ancho."""
    height, width = head.shape
    top = head[:fill_rows]
    in_column = top.any(axis=0)
    first_rows = _smooth_edge(np.where(in_column, top.argmax(axis=0), fill_rows).astype(np.float32))
    in_row = head.any(axis=1)
    lefts = np.where(in_row, head.argmax(axis=1), width)
    rights = np.where(in_row, width - 1 - head[:, ::-1].argmax(axis=1), -1)
    lefts = _sliding_extreme(lefts, reach_rows, np.min, width)[:fill_rows]
    rights = _sliding_extreme(rights, reach_rows, np.max, -1)[:fill_rows]
    rows = np.arange(fill_rows, dtype=np.float32)[:, None]
    columns = np.arange(width)[None, :]
    return (rows >= first_rows[None, :]) & (columns >= lefts[:, None]) & (columns <= rights[:, None])


def person_mask(analysis_frame, eye_center_source):
    """Máscara L (blanco = persona) del tamaño del cuadro de análisis (media resolución del crudo): se encuadra
    con framing.apply_framing(..., source_scale=ancho de la máscara / 1080), sin agrandarla antes.

    Debajo de los hombros es lo que parece persona (_foreground). En la zona de la cabeza (los ojos ± HEAD_HALF_WIDTH,
    desde HEAD_SEARCH_ABOVE_EYES arriba de los ojos hasta los hombros), la cabeza: lo conectado con la cara
    (_connected_to; la conexión puede pasar por el cuerpo, más abajo) rellenado como dice _head_fill. Lo que parece
    persona pero no toca la cara (el techo, la pared oscura, un cuadro colgado lejos) no cuenta. Si alrededor de los
    ojos no hay nada que parezca persona, en la zona de la cabeza no se rellena nada."""
    foreground = _foreground(analysis_frame)
    height, width = foreground.shape
    scale = width / CANVAS_SIZE[0]
    eye_x, eye_y = eye_center_source[0] * scale, eye_center_source[1] * scale
    head_left = int(np.clip(eye_x - HEAD_HALF_WIDTH_SOURCE_PX * scale, 0, width))
    head_right = int(np.clip(eye_x + HEAD_HALF_WIDTH_SOURCE_PX * scale, 0, width))
    search_top = int(np.clip(eye_y - HEAD_SEARCH_ABOVE_EYES_SOURCE_PX * scale, 0, height))
    shoulders_row = int(np.clip(eye_y + SHOULDERS_BELOW_EYES_SOURCE_PX * scale, 0, height))
    mask = np.zeros_like(foreground)
    mask[shoulders_row:] = foreground[shoulders_row:]
    if head_right > head_left and shoulders_row > search_top:
        region = foreground[search_top:, head_left:head_right]
        seed = np.zeros_like(region)
        seed_left = int(np.clip(eye_x - FACE_SEED_HALF_WIDTH_SOURCE_PX * scale, head_left, head_right)) - head_left
        seed_right = int(np.clip(eye_x + FACE_SEED_HALF_WIDTH_SOURCE_PX * scale, head_left, head_right)) - head_left
        seed_top = int(np.clip(eye_y, search_top, height)) - search_top
        seed_bottom = int(np.clip(eye_y + FACE_SEED_BELOW_EYES_SOURCE_PX * scale, search_top, height)) - search_top
        seed[seed_top:seed_bottom, seed_left:seed_right] = True
        head = _connected_to(region, seed)
        reach_rows = int(round(ROW_SPAN_REACH_SOURCE_PX * scale))
        mask[search_top:shoulders_row, head_left:head_right] |= _head_fill(head, shoulders_row - search_top, reach_rows)
    return Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(EDGE_FEATHER_PX))
