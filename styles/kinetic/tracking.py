"""Seguimiento del centro de los ojos cuadro a cuadro (correlación normalizada con numpy, sin OpenCV).

Cómo se sigue (desde el 27/11/2026; ver M16 en audit/improvements.json):
  1. La plantilla es la franja de los ojos del cuadro de arranque (el punto que da el plan) y no cambia nunca. Antes se
     iba mezclando con lo que encontraba en cada cuadro: cada pequeño error quedaba en la plantilla y, en una grabación
     larga, el punto se corría de a poco de los ojos a la nariz y salía de la cara (TUSM1096: 230 px a los 65 s).
  2. En cada cuadro se busca esa franja en todo el cuadro, no solo cerca del cuadro anterior: correlación normalizada
     (NCC, de -1 a 1: no le importa si la toma está más clara u oscura) a media resolución, con FFT. Quedan los
     CANDIDATES_PER_FRAME lugares más parecidos. Así, después de un movimiento brusco o de un corte, la cara se vuelve
     a encontrar en vez de perderse para siempre.
  3. Entre los candidatos de todos los cuadros se elige el camino más parecido que no salta sin razón (Viterbi):
     moverse cuesta MOTION_COST_PER_PX por píxel de un cuadro al siguiente. En un corte la cara puede aparecer en otro
     lado y moverse cuesta diez veces menos (CUT_MOTION_COST_PER_PX), pero no es gratis: si lo fuera, un corte de la
     misma toma (cámara quieta) dejaba al camino irse al fondo por un cuadro y volver gratis en el siguiente (#4, a los
     48,5 s). Un cuadro raro (un parpadeo, una mano delante) no arrastra el punto a otro lado.
  4. El punto elegido se afina a resolución completa y se suaviza sin mezclar los dos lados de un corte.
  5. El ancho de la franja depende de qué tan lejos grabó la persona (desde el 27/11/2026; ver M17): la de siempre
     (TEMPLATE_HALF_WIDTH × TEMPLATE_HALF_HEIGHT, 288×104 px del crudo) es para una cara de cerca. Con la cara chica (en
     #4 hay ~100 px del crudo de un ojo al otro; en IMG_4554, 175) esa franja abarca mucha pared y los cuadros colgados
     al lado de la cabeza, y lo que más pesa en ella es la pared: el camino se iba a los cuadros, al techo o se quedaba
     quieto en la pared mientras la cara se movía. Por eso se sigue con cada franja de BAND_SCALES (de la más ancha a
     la más angosta) y se usa la del camino en el que los ojos más se parecen a los del arranque medidos con todas las
     franjas (band_agreement). Los ojos se parecen en las cuatro; un camino pegado a la pared se parece solo con la
     franja ancha (que tiene la pared) y uno en algo que se parece a los ojos solo de cerca (el cuello de la remera),
     solo con la angosta. Ante un casi empate (BAND_AGREEMENT_TOLERANCE) gana la más ancha: una cara de cerca se sigue
     igual que antes.
Cada cuadro tiene además su parecido con la franja de arranque: si baja de DOUBTFUL_SIMILARITY por al menos
DOUBTFUL_SECONDS, el render avisa (doubtful_stretches) para que se mire ese tramo en la hoja de cuadros.

Si el plan ya tiene los ojos medidos (<video>.eyes.json, contrato en verification/reel_contracts.py), el render los usa
tal cual (load_eye_track) en vez de seguirlos.
"""
import json
import os
from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

import kinetic_paths  # noqa: F401  (suma verification/, donde está el contrato de <video>.eyes.json)
from constants import CANVAS_WIDTH, TRACKING_SIZE
from reel_contracts import EYES_CENTERS_KEY, EYES_DESCRIPTION_KEY, EYES_FPS_KEY
from video_io import TRAILING_REPEAT_LIMIT, FrameReader

# La franja de los ojos de una cara de cerca, en píxeles del cuadro de seguimiento (270×480: un píxel son 4 del crudo)
TEMPLATE_HALF_WIDTH = 36
TEMPLATE_HALF_HEIGHT = 13
# Los anchos de franja que se prueban (proporción de la de siempre), de la más ancha a la más angosta. En #4 (cara a
# ~100 px de un ojo al otro) la de siempre se iba a la pared en 850 de 1577 cuadros; con 0,8 y 0,65, ninguno. La más
# angosta es 0,5 (36×12): con menos, la franja tiene tan pocos píxeles a media resolución que se confunde con cualquier
# cosa; ya con 0,5, en #4 se iba al cuello de la remera (619 cuadros) y se elige solo si las demás quedan peor.
BAND_SCALES = (1.0, 0.8, 0.65, 0.5)
# Una franja más angosta reemplaza a una más ancha solo si los ojos de su camino se parecen a los del arranque más que
# esto (NCC promedio con todas las franjas, _band_agreement). Medido: en TUSM1096 e IMG_4554 (caras de cerca, ya
# revisadas en M16) la franja de siempre queda a 0,001 y 0,004 de la mejor; en #4, 0,085 abajo y en su tercer gancho,
# 0,096.
BAND_AGREEMENT_TOLERANCE = 0.015
# Los candidatos se buscan a media resolución (cuatro veces menos cuentas) y el elegido se afina a resolución completa
DETECTION_FACTOR = 2
CANDIDATES_PER_FRAME = 8
CANDIDATE_SPACING_PX = 3          # dos candidatos de un cuadro están al menos así de lejos (a media resolución)
# Además, cada cuadro sigue de cerca los FOLLOWED_PATHS mejores caminos del anterior (hasta FOLLOW_RADIUS_PX a media
# resolución: 6 son 48 px del crudo por cuadro, más rápido que cualquier movimiento de cabeza en TUSM1096 e IMG_4554)
FOLLOWED_PATHS = 4
FOLLOW_RADIUS_PX = 6
REFINE_RADIUS_PX = 2              # cuánto se puede correr el punto al afinarlo (resolución completa)
# Cuánto parecido «cuesta» mover el punto un píxel (del cuadro de seguimiento) de un cuadro al siguiente. Medido en
# TUSM1096: de 0,02 a 0,04 dan el mismo camino; con 0,005 el punto llegaba a saltar a la pared.
MOTION_COST_PER_PX = 0.03
# En un corte, diez veces menos: saltar 50 px (la cara en otro lado después del corte) cuesta 0,15, menos que lo que
# se gana en un cuadro; ir al fondo 300 px y volver en el cuadro siguiente cuesta 1,8 (0,9 de ida y 0,9 de vuelta),
# más de lo que se puede ganar en un cuadro. En TUSM1096 e IMG_4554 el camino queda idéntico al de los saltos gratis.
CUT_MOTION_COST_PER_PX = 0.003
SMOOTHING_WINDOW = 3
# Parecido (NCC) de la franja de los ojos que ya es dudoso: en TUSM1096 e IMG_4554, con la cara de frente, de costado,
# inclinada o con los ojos cerrados, el camino elegido nunca bajó de 0,33; con la cara tapada (la prueba sintética)
# queda por debajo de 0,3. Un cuadro suelto no avisa: tiene que durar DOUBTFUL_SECONDS.
DOUBTFUL_SIMILARITY = 0.3
DOUBTFUL_SECONDS = 0.5
VARIANCE_FLOOR = 1e-6
# Menos variación que esto (desvío en niveles de gris de 0 a 255) es una zona pareja: ahí no hay ojos que buscar
MIN_STD_LEVELS = 1.0
EYE_TRACK_DECIMALS = 1


class EyeTrackError(ValueError):
    """<video>.eyes.json no se puede usar: falta, no tiene la forma del contrato o no alcanza para el video."""


@dataclass(frozen=True)
class EyeTrack:
    """El seguimiento de todo el video: centers (N×2: en píxeles del crudo 1080×1920 con track_eye_band_with_similarity,
    del cuadro de seguimiento con follow_eye_band) y similarity (N, de -1 a 1: el parecido de cada punto con la franja de
    los ojos del arranque). band_scale es el ancho de la franja que se usó (proporción de la de siempre, BAND_SCALES) y
    band_agreement, cuánto se parecen los ojos del camino a los del arranque con todas las franjas (_band_agreement)."""
    centers: np.ndarray
    similarity: np.ndarray
    band_scale: float = 1.0
    band_agreement: float = 1.0


def _fast_length(value):
    """El largo más chico ≥ value que solo tiene factores 2, 3 y 5 (la FFT es rápida con esos largos)."""
    length = value
    while True:
        rest = length
        for factor in (2, 3, 5):
            while rest % factor == 0:
                rest //= factor
        if rest == 1:
            return length
        length += 1


def _window_sums(values, height, width):
    """Suma de cada ventana height×width de values (con una tabla acumulada: no depende del tamaño de la ventana)."""
    table = np.zeros((values.shape[0] + 1, values.shape[1] + 1), np.float64)
    table[1:, 1:] = values.cumsum(0, dtype=np.float64).cumsum(1)
    return table[height:, width:] - table[:-height, width:] - table[height:, :-width] + table[:-height, :-width]


class _Correlator:
    """NCC de una plantilla en todas las posiciones de cuadros de un mismo tamaño, con FFT."""

    def __init__(self, template, frame_shape):
        self.height, self.width = template.shape
        zero_mean = template.astype(np.float64) - template.mean()
        self.norm = float(np.sqrt((zero_mean ** 2).sum()))
        self.shape = (_fast_length(frame_shape[0] + self.height), _fast_length(frame_shape[1] + self.width))
        self.kernel = np.conj(np.fft.rfft2(zero_mean.astype(np.float32), self.shape))

    def scores(self, frame):
        """NCC con la esquina de arriba a la izquierda de la plantilla en cada (fila, columna) válida."""
        values = frame.astype(np.float32)
        rows, columns = values.shape[0] - self.height + 1, values.shape[1] - self.width + 1
        product = np.fft.irfft2(np.fft.rfft2(values, self.shape) * self.kernel, self.shape)[:rows, :columns]
        sums = _window_sums(values, self.height, self.width)
        squares = _window_sums(values.astype(np.float64) ** 2, self.height, self.width)
        variance = np.maximum(squares - sums ** 2 / (self.height * self.width), VARIANCE_FLOOR)
        scores = product / (np.sqrt(variance) * self.norm + VARIANCE_FLOOR)
        # Una ventana pareja (pared lisa, zona quemada) no se parece a nada: sin esto, el ruido de la FFT dividido por
        # una varianza casi nula daba parecidos al azar
        scores[variance < MIN_STD_LEVELS ** 2 * self.height * self.width] = 0.0
        return scores


def _half(frame):
    """El cuadro a media resolución (promedio de cada 2×2)."""
    height = frame.shape[0] // DETECTION_FACTOR * DETECTION_FACTOR
    width = frame.shape[1] // DETECTION_FACTOR * DETECTION_FACTOR
    blocks = frame[:height, :width].astype(np.float32).reshape(height // DETECTION_FACTOR, DETECTION_FACTOR,
                                                                width // DETECTION_FACTOR, DETECTION_FACTOR)
    return blocks.mean(axis=(1, 3))


def _band_half_size(band_scale):
    """Medio ancho y medio alto de la franja de los ojos de ese ancho (proporción de la de siempre), en píxeles del
    cuadro de seguimiento."""
    return int(round(TEMPLATE_HALF_WIDTH * band_scale)), int(round(TEMPLATE_HALF_HEIGHT * band_scale))


def _template(frame, center, half_size=(TEMPLATE_HALF_WIDTH, TEMPLATE_HALF_HEIGHT)):
    """La franja de los ojos alrededor de center (en píxeles del cuadro de seguimiento); half_size es (medio ancho,
    medio alto), por defecto el de la franja de siempre."""
    x, y = center
    half_width, half_height = half_size
    return frame[y - half_height:y + half_height, x - half_width:x + half_width].astype(np.float32)


def _corner_to_center(row, column, template_shape):
    """La esquina de una ventana del mapa a media resolución → el centro de los ojos a resolución completa."""
    return ((column + template_shape[1] / 2) * DETECTION_FACTOR, (row + template_shape[0] / 2) * DETECTION_FACTOR)


def _candidates(scores, template_shape, leaders):
    """Los candidatos de un cuadro: centros (a resolución completa) y parecido.

    Son los CANDIDATES_PER_FRAME máximos más altos del mapa, separados entre sí, y además, por cada leader (los mejores
    caminos hasta el cuadro anterior), el máximo cerca y el mismo lugar. Sin el máximo cerca, una cara de costado o
    con los ojos cerrados podía quedar fuera de los más parecidos de todo el cuadro (detrás de un cuadro colgado en la
    pared): el camino tenía que saltar a otro lado aunque la cara siguiera ahí (IMG_4554, 18,4 s). Sin el mismo lugar,
    en una zona pareja (todo empata) el máximo cerca es siempre la esquina de la ventana y el punto se iba corriendo."""
    work = scores.copy()
    taken = []
    for _ in range(CANDIDATES_PER_FRAME):
        row, column = np.unravel_index(int(work.argmax()), work.shape)
        if not np.isfinite(work[row, column]):
            break
        taken.append((row, column))
        work[max(0, row - CANDIDATE_SPACING_PX):row + CANDIDATE_SPACING_PX + 1,
             max(0, column - CANDIDATE_SPACING_PX):column + CANDIDATE_SPACING_PX + 1] = -np.inf
    for leader_x, leader_y in leaders:
        center_row = int(np.clip(round(leader_y / DETECTION_FACTOR - template_shape[0] / 2), 0, scores.shape[0] - 1))
        center_column = int(np.clip(round(leader_x / DETECTION_FACTOR - template_shape[1] / 2), 0, scores.shape[1] - 1))
        top, left = max(0, center_row - FOLLOW_RADIUS_PX), max(0, center_column - FOLLOW_RADIUS_PX)
        window = scores[top:center_row + FOLLOW_RADIUS_PX + 1, left:center_column + FOLLOW_RADIUS_PX + 1]
        row, column = np.unravel_index(int(window.argmax()), window.shape)
        for candidate in ((top + row, left + column), (center_row, center_column)):
            if all(abs(candidate[0] - other_row) > CANDIDATE_SPACING_PX
                   or abs(candidate[1] - other_column) > CANDIDATE_SPACING_PX for other_row, other_column in taken):
                taken.append(candidate)
    centers = [_corner_to_center(row, column, template_shape) for row, column in taken]
    values = [float(scores[row, column]) for row, column in taken]
    return np.array(centers, np.float64), np.array(values, np.float64)


class _BestPath:
    """Viterbi: elige, cuadro por cuadro, el candidato que maximiza la suma de parecidos menos MOTION_COST_PER_PX por
    píxel recorrido entre cuadros seguidos (CUT_MOTION_COST_PER_PX al entrar a un cuadro de corte)."""

    def __init__(self, cut_frames):
        self.cut_frames = set(cut_frames)
        self.candidates = []
        self.choices = []
        self.totals = None

    def leaders(self):
        """Los centros del cuadro anterior con los mejores caminos (los que conviene seguir de cerca)."""
        if self.totals is None:
            return []
        best = np.argsort(self.totals)[::-1][:FOLLOWED_PATHS]
        return [tuple(self.candidates[-1][0][choice]) for choice in best]

    def add(self, index, centers, values):
        if self.totals is None:
            self.totals = values.copy()
        else:
            previous_centers = self.candidates[-1][0]
            distance = np.hypot(centers[:, None, 0] - previous_centers[None, :, 0],
                                centers[:, None, 1] - previous_centers[None, :, 1])
            cost = CUT_MOTION_COST_PER_PX if index in self.cut_frames else MOTION_COST_PER_PX
            reach = self.totals[None, :] - cost * distance
            previous = reach.argmax(axis=1)
            self.totals = reach[np.arange(len(values)), previous] + values
            self.choices.append(previous)
        self.candidates.append((centers, values))

    def path(self):
        chosen = [int(self.totals.argmax())]
        for previous in reversed(self.choices):
            chosen.append(int(previous[chosen[-1]]))
        chosen.reverse()
        return [self.candidates[index][0][choice] for index, choice in enumerate(chosen)]


def _refine(frame, template, center):
    """El punto afinado a resolución completa (con medio píxel de precisión) y su parecido con la plantilla."""
    height, width = template.shape
    radius = REFINE_RADIUS_PX
    x = int(np.clip(round(center[0]), width // 2 + radius, frame.shape[1] - width // 2 - radius))
    y = int(np.clip(round(center[1]), height // 2 + radius, frame.shape[0] - height // 2 - radius))
    region = frame[y - height // 2 - radius:y + height // 2 + radius, x - width // 2 - radius:x + width // 2 + radius]
    windows = sliding_window_view(region.astype(np.float32), template.shape)
    windows = windows - windows.mean(axis=(2, 3), keepdims=True)
    zero_template = template - template.mean()
    numerator = (windows * zero_template).sum(axis=(2, 3))
    denominator = np.sqrt((windows ** 2).sum(axis=(2, 3)) * (zero_template ** 2).sum()) + VARIANCE_FLOOR
    scores = numerator / denominator
    row, column = np.unravel_index(int(scores.argmax()), scores.shape)
    offset_x = _parabola_peak(scores[row, column - 1], scores[row, column], scores[row, column + 1]) \
        if 0 < column < scores.shape[1] - 1 else 0.0
    offset_y = _parabola_peak(scores[row - 1, column], scores[row, column], scores[row + 1, column]) \
        if 0 < row < scores.shape[0] - 1 else 0.0
    return (x - radius + column + offset_x, y - radius + row + offset_y), float(scores[row, column])


def _parabola_peak(before, peak, after):
    curvature = before - 2 * peak + after
    return 0.0 if abs(curvature) < VARIANCE_FLOOR else float(np.clip(0.5 * (before - after) / curvature, -0.5, 0.5))


def _follow_band(frames, start_index, start_center, cut_frames, template):
    """El seguimiento con esa franja de los ojos (del cuadro de arranque): EyeTrack en píxeles del cuadro de
    seguimiento, sin suavizar."""
    small_template = _half(template)
    correlator = _Correlator(small_template, _half(frames[0]).shape)
    best_path = _BestPath(cut_frames)
    for index, frame in enumerate(frames):
        if index == start_index:
            best_path.add(index, np.array([start_center], np.float64), np.array([1.0]))
        else:
            best_path.add(index, *_candidates(correlator.scores(_half(frame)), small_template.shape,
                                              best_path.leaders()))
    centers, similarity = [], []
    for index, (frame, center) in enumerate(zip(frames, best_path.path())):
        if index == start_index:
            refined, value = start_center, 1.0
        else:
            refined, value = _refine(frame, template, center)
        centers.append(refined)
        similarity.append(value)
    return EyeTrack(np.array(centers, np.float32), np.array(similarity, np.float32))


def _band_agreement(frames, start_index, centers, templates):
    """Cuánto se parecen los ojos de un camino a los del arranque, con todas las franjas: el promedio, en todos los
    cuadros menos el de arranque, del parecido (NCC afinada) de cada franja en el punto del camino. Un camino en los
    ojos se parece con todas; uno que se fue a la pared, solo con la franja que tiene pared (en #4: 0,53 el de la
    franja de siempre, 0,62 el de la de 0,8, que queda en los ojos)."""
    values = [_refine(frame, template, center)[1]
              for index, (frame, center) in enumerate(zip(frames, centers)) if index != start_index
              for template in templates]
    return float(np.mean(values)) if values else 1.0


def follow_eye_band(frames, start_index, start_center, cut_frames=()):
    """El seguimiento sobre cuadros ya leídos (grises, del tamaño de seguimiento), en esos mismos píxeles.

    frames: secuencia de cuadros 2D; start_index y start_center (x, y): dónde están los ojos en un cuadro (el camino
    pasa siempre por ahí); cut_frames: los cuadros que empiezan después de un corte. Se sigue con cada franja de
    BAND_SCALES y se devuelve el seguimiento de la más ancha cuyos ojos se parecen a los del arranque (band_agreement)
    casi tanto (BAND_AGREEMENT_TOLERANCE) como los del mejor: EyeTrack en píxeles del cuadro de seguimiento, sin
    suavizar, con band_scale y band_agreement."""
    start_center = (int(round(start_center[0])), int(round(start_center[1])))
    if _template(frames[start_index], start_center).std() < MIN_STD_LEVELS:
        # Ahí no hay nada que seguir (el punto de arranque cae en una zona pareja): el punto queda quieto y el
        # parecido en 0, así el render avisa que no encuentra los ojos
        similarity = np.zeros(len(frames), np.float32)
        similarity[start_index] = 1.0
        return EyeTrack(np.tile(np.array(start_center, np.float32), (len(frames), 1)), similarity)
    templates = [_template(frames[start_index], start_center, _band_half_size(band_scale))
                 for band_scale in BAND_SCALES]
    tracks = [_follow_band(frames, start_index, start_center, cut_frames, template) for template in templates]
    agreements = [_band_agreement(frames, start_index, track.centers, templates) for track in tracks]
    chosen = next(index for index, agreement in enumerate(agreements)
                  if agreement >= max(agreements) - BAND_AGREEMENT_TOLERANCE)
    return EyeTrack(tracks[chosen].centers, tracks[chosen].similarity, BAND_SCALES[chosen], agreements[chosen])


def track_eye_band_with_similarity(video_path, fps, frame_count, start_time, start_center_source, cut_times):
    """El seguimiento de todo el video en píxeles del crudo (1080×1920), suavizado, con el parecido de cada cuadro y la
    franja que se usó (EyeTrack.band_scale)."""
    scale = CANVAS_WIDTH / TRACKING_SIZE[0]
    reader = FrameReader(video_path, TRACKING_SIZE, fps, gray=True)
    try:
        frames = [reader.read().copy() for _ in range(frame_count)]
    finally:
        reader.close()
    start_index = min(frame_count - 1, int(round(start_time * fps)))
    start_center = (start_center_source[0] / scale, start_center_source[1] / scale)
    cut_frames = cut_frame_indices(cut_times, fps)
    track = follow_eye_band(frames, start_index, start_center, cut_frames)
    return EyeTrack(_smooth(track.centers * scale, cut_frames), track.similarity, track.band_scale,
                    track.band_agreement)


def track_eye_band(video_path, fps, frame_count, start_time, start_center_source, cut_times):
    """Centro de la franja de los ojos en coordenadas del crudo (1080×1920) para cada cuadro."""
    return track_eye_band_with_similarity(video_path, fps, frame_count, start_time, start_center_source,
                                          cut_times).centers


def cut_frame_indices(cut_times, fps):
    """Los cuadros donde la cara puede saltar: el de cada corte y el siguiente (el tiempo del corte se redondea)."""
    return {int(round(time * fps)) + offset for time in cut_times for offset in (0, 1)}


def _smooth(track, cut_frames):
    """Promedio corto para quitar temblor, sin mezclar posiciones de los dos lados de un corte."""
    smoothed = track.copy()
    half = SMOOTHING_WINDOW // 2
    for index in range(len(track)):
        neighbors = [index]
        for offset in range(1, half + 1):
            if index - offset >= 0 and not any(index - offset < cut <= index for cut in cut_frames):
                neighbors.append(index - offset)
            if index + offset < len(track) and not any(index < cut <= index + offset for cut in cut_frames):
                neighbors.append(index + offset)
        smoothed[index] = track[neighbors].mean(axis=0)
    return smoothed


def doubtful_stretches(similarity, fps, threshold=DOUBTFUL_SIMILARITY, min_seconds=DOUBTFUL_SECONDS):
    """Los tramos de al menos min_seconds en que el punto se parece poco a la franja de los ojos del arranque:
    [(inicio, fin, parecido más bajo), …] en segundos. Ahí puede haberse perdido (o la cara está tapada o de perfil)."""
    stretches = []
    low = np.asarray(similarity) < threshold
    index = 0
    while index < len(low):
        if not low[index]:
            index += 1
            continue
        end = index
        while end < len(low) and low[end]:
            end += 1
        if (end - index) / fps >= min_seconds:
            stretches.append((index / fps, end / fps, float(np.min(similarity[index:end]))))
        index = end
    return stretches


def load_eye_track(path, fps, frame_count):
    """Los ojos medidos de <video>.eyes.json, uno por cuadro a fps cuadros por segundo (píxeles del crudo 1080×1920).

    Si el archivo tiene otros cuadros por segundo, se toma el centro más cercano en el tiempo. Si le faltan hasta
    TRAILING_REPEAT_LIMIT cuadros al final (redondeo), se repite el último; si le faltan más, EyeTrackError."""
    name = os.path.basename(path)
    try:
        with open(path, encoding="utf-8") as eyes_file:
            data = json.load(eyes_file)
    except (OSError, json.JSONDecodeError) as error:
        raise EyeTrackError(f"tracking.load_eye_track: no pude leer los ojos medidos «{path}»: {error}") from error
    source_fps = data.get(EYES_FPS_KEY) if isinstance(data, dict) else None
    centers = data.get(EYES_CENTERS_KEY) if isinstance(data, dict) else None
    if not (isinstance(source_fps, (int, float)) and not isinstance(source_fps, bool) and source_fps > 0):
        raise EyeTrackError(f"tracking.load_eye_track: «{name}» tiene que decir \"{EYES_FPS_KEY}\" (un número mayor que 0)")
    if not (isinstance(centers, list) and centers and all(
            isinstance(center, list) and len(center) == 2
            and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in center)
            for center in centers)):
        raise EyeTrackError(f"tracking.load_eye_track: en «{name}», \"{EYES_CENTERS_KEY}\" tiene que ser una lista de "
                            "[x, y] (un centro de los ojos por cuadro, en píxeles del crudo)")
    measured = np.array(centers, np.float32)
    times = np.arange(frame_count) / fps
    indices = np.floor(times * source_fps + 0.5).astype(int)
    missing = int(indices.max(initial=-1)) - (len(measured) - 1)
    if missing > TRAILING_REPEAT_LIMIT * max(1.0, source_fps / fps):
        raise EyeTrackError(f"tracking.load_eye_track: «{name}» tiene {len(measured)} centros a {source_fps:g} cuadros por "
                            f"segundo ({len(measured) / source_fps:.2f} s) y el video dura {frame_count / fps:.2f} s: "
                            "medí los ojos de todo el video")
    return measured[np.minimum(indices, len(measured) - 1)]


def write_eye_track(path, centers, fps, description):
    """Escribe <video>.eyes.json con el contrato (fps, un centro [x, y] por cuadro y para qué es)."""
    rounded = [[round(float(x), EYE_TRACK_DECIMALS), round(float(y), EYE_TRACK_DECIMALS)] for x, y in centers]
    with open(path, "w", encoding="utf-8") as eyes_file:
        json.dump({EYES_DESCRIPTION_KEY: description, EYES_FPS_KEY: fps, EYES_CENTERS_KEY: rounded}, eyes_file,
                  ensure_ascii=False)
