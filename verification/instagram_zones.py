"""Zonas de un reel que tapa Instagram cuando se mira en pantalla completa, y el área segura para el contenido.

Lo usan el verificador (para avisar si un texto o un gráfico cae debajo de los botones) y el motor kinético (para
ubicar textos y gráficos adentro del área segura). Todo está en píxeles de un reel de 1080×1920; con otro tamaño se
escala en proporción. Las cajas son (x0, y0, x1, y1) con x1 e y1 exclusivos. Los números de cada zona están juntos,
abajo de este texto: para cambiar una zona se cambia ahí y nada más.

De dónde salen: dos capturas de pantalla de Guido del 26/11/2026, en su iPhone 17 Pro Max, pestaña Reels. El reel
llena el alto de la pantalla y se recortan unos 98 px de cada costado. En píxeles del video:
  · arriba, la hora y la batería van de y = 51 a 80, y con la isla llegan hasta ~96 px. En el primer reel, además,
    está la fila «+ Reels Amigos» (y = 155 a 195, x = 135 a 694); desde el segundo reel en adelante no está;
  · a la derecha, la columna de íconos (me gusta, comentar, compartir, guardar, menú y audio) va de x = 861 a 951 y
    de y = 955 (el corazón) hasta 1661;
  · abajo, sin más filas, el usuario arranca en y = 1556 y cada fila mide unos 41 px (usuario, «Traducir con IA»,
    descripción). En la segunda captura hay una fila más debajo de la descripción («… sigue esta cuenta», que ve
    cualquiera que tenga un amigo que sigue la cuenta) y todo el bloque sube unos 47 px: el círculo de la foto de
    perfil arranca en ~1476, el usuario en 1509, la descripción va de 1594 a 1618 y «sigue esta cuenta» de 1658 a
    1676. Los hashtags no agrandan nada: la descripción va en una línea cortada con «…» hasta que la tocan;
  · la barra de navegación va de y = 1722 a 1904.
Antes se usaban medidas de terceros y el Ads Guide de Meta (dejar libre el 14 % de arriba y el 6 % de cada costado:
https://www.facebook.com/business/ads-guide/update/image/instagram-reels): del 6 % queda el aire de arriba y abajo,
que igual cae adentro de las zonas.

Qué tapa siempre (ZONES) y qué tapa a veces (CAUTION_ZONES):
  · top_bar (siempre): de 0 a 108, la hora, la batería y la isla, con aire;
  · top_caution (a veces, «zona de precaución»): de 108 a 215, «+ Reels Amigos» del primer reel, con 20 px de aire.
    Guido, 26/11/2026: «cuando vos scrolleás al segundo reel en adelante, la parte de volver, el reels y amigos
    desaparece. Entonces podés agregar una zona amarilla […] como de warning». Se puede usar con un texto que se
    distinga de la interfaz de Instagram (stands_out): «el problema es cuando es chiquitito y se puede llegar a
    confundir con los botones». El área segura no la incluye: el contenido va abajo de 215 salvo a propósito;
  · right_buttons (siempre): x ≥ 845 desde y = 900, con aire a los costados de los íconos y 55 px arriba del corazón,
    hasta donde empieza la parte de abajo;
  · bottom_caption (siempre): y ≥ 1460, para que entre la fila «sigue esta cuenta» (el círculo de la foto, en 1476).
Además, aire a los costados: 130 px, porque el iPhone recorta ~98 px por costado al llenar la pantalla.
"""
from dataclasses import dataclass

from reel_contracts import LAYOUT_WEIGHTS, WEIGHT_BOLD, WEIGHT_HEAVY
from reel_contracts import REEL_SIZE as FRAME_SIZE   # las zonas se miden en un reel de este tamaño

# ── Los números de las zonas (1080×1920), medidos en las capturas de Guido del 26/11/2026 ──
SIDE_MARGIN_PX = 130                # aire a los costados: ~98 px de recorte del iPhone y ~32 de aire
VERTICAL_MARGIN_PX = 65             # aire arriba y abajo (6 % de Meta): mandan las zonas, que son más grandes
TOP_BAR_HEIGHT_PX = 108             # siempre: la hora, la batería y la isla (hasta ~96 px)
TOP_CAUTION_BOTTOM_PX = 215         # a veces: «+ Reels Amigos» del primer reel (termina en 195) y su aire
RIGHT_BUTTONS_LEFT_PX = 845         # los íconos arrancan en x = 861
RIGHT_BUTTONS_TOP_PX = 900          # el corazón arranca en y = 955
BOTTOM_CAPTION_TOP_PX = 1460        # con la fila «sigue esta cuenta», la foto de perfil arranca en ~1476
# ── Cuándo un texto se distingue de la interfaz de Instagram (la zona de precaución) ──
# La interfaz es texto blanco del tamaño de «Reels»: la fila «+ Reels Amigos» mide ~40 px de alto en el video.
INSTAGRAM_UI_TEXT_HEIGHT_PX = 40
# Un texto blanco (o gris) se distingue si es grueso (heavy o bold) y al menos el doble de alto que la interfaz. En el
# plan de ejemplo (EXEN6302), medido a tamaño de reposo: las palabras pesadas blancas miden de 80 a 169 px de tinta; los
# subtítulos bold blancos, de 40 a 171 (mediana 75: «a» y «en» miden 40, lo mismo que «Reels Amigos»); los serif
# (finos), de 30 a 102.
CAUTION_WHITE_MIN_HEIGHT_PX = 2 * INSTAGRAM_UI_TEXT_HEIGHT_PX
# Un texto de color (amarillo, rojo…) se distingue aunque sea fino, si no es chico: al menos 1,5 veces la interfaz. En
# el plan de ejemplo, las palabras de color miden de 83 a 154 px de tinta.
CAUTION_ACCENT_MIN_HEIGHT_PX = INSTAGRAM_UI_TEXT_HEIGHT_PX * 3 // 2

# El grosor de un texto, como lo dice el layout del motor («weight»: el de su tipografía, en reel_contracts.py)
WEIGHTS = LAYOUT_WEIGHTS
THICK_WEIGHTS = (WEIGHT_HEAVY, WEIGHT_BOLD)


@dataclass(frozen=True)
class Zone:
    """Una parte del cuadro: name (identificador), label (cómo se le dice a la persona) y box (x0, y0, x1, y1)."""
    name: str
    label: str
    box: tuple


TOP_BAR = Zone("top_bar", "la barra de arriba de Instagram (la hora, la batería y la cámara)",
               (0, 0, FRAME_SIZE[0], TOP_BAR_HEIGHT_PX))
RIGHT_BUTTONS = Zone("right_buttons", "la columna de íconos de la derecha (me gusta, comentar, compartir, guardar y audio)",
                     (RIGHT_BUTTONS_LEFT_PX, RIGHT_BUTTONS_TOP_PX, FRAME_SIZE[0], BOTTOM_CAPTION_TOP_PX))
BOTTOM_CAPTION = Zone("bottom_caption", "la parte de abajo de Instagram (usuario, descripción, audio y navegación)",
                      (0, BOTTOM_CAPTION_TOP_PX, FRAME_SIZE[0], FRAME_SIZE[1]))
TOP_CAUTION = Zone("top_caution", "la zona de precaución de arriba (en el primer reel, «+ Reels Amigos»)",
                   (0, TOP_BAR_HEIGHT_PX, FRAME_SIZE[0], TOP_CAUTION_BOTTOM_PX))
ZONES = (TOP_BAR, RIGHT_BUTTONS, BOTTOM_CAPTION)
CAUTION_ZONES = (TOP_CAUTION,)
EDGE_ZONE_NAME = "edge"
EDGE_ZONE_LABEL = f"el aire de los bordes ({SIDE_MARGIN_PX} px a los costados)"


def _scale(box, width, height):
    """Una caja de 1080×1920 llevada a otro tamaño de cuadro (redondeada a píxeles enteros)."""
    scale_x, scale_y = width / FRAME_SIZE[0], height / FRAME_SIZE[1]
    x0, y0, x1, y1 = box
    return (round(x0 * scale_x), round(y0 * scale_y), round(x1 * scale_x), round(y1 * scale_y))


def _overlaps(first, second):
    """¿Las dos cajas comparten algún píxel? (x1 e y1 exclusivos)"""
    return first[0] < second[2] and second[0] < first[2] and first[1] < second[3] and second[1] < first[3]


def zones(width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """Las zonas que Instagram tapa siempre, para un cuadro de ese tamaño."""
    return tuple(Zone(zone.name, zone.label, _scale(zone.box, width, height)) for zone in ZONES)


def caution_zones(width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """Las zonas de precaución (Instagram las tapa a veces), para un cuadro de ese tamaño."""
    return tuple(Zone(zone.name, zone.label, _scale(zone.box, width, height)) for zone in CAUTION_ZONES)


def edge_zone(width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """El aire de los bordes como zona: su box es el cuadro entero y se toca al salir del rectángulo interior."""
    return Zone(EDGE_ZONE_NAME, EDGE_ZONE_LABEL, (0, 0, width, height))


def inner_frame(width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """El cuadro sin el aire de los bordes (SIDE_MARGIN_PX a los costados, VERTICAL_MARGIN_PX arriba y abajo)."""
    margin_x, margin_y = _scale((SIDE_MARGIN_PX, VERTICAL_MARGIN_PX, 0, 0), width, height)[:2]
    return (margin_x, margin_y, width - margin_x, height - margin_y)


def safe_area(width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """El rectángulo más grande donde el contenido no toca ninguna zona (tampoco la de precaución) ni el aire.

    Va de la zona de precaución de arriba hasta la parte de abajo y, a lo ancho, hasta la columna de íconos. Arriba
    de esa columna (antes de RIGHT_BUTTONS_TOP_PX) se puede llegar más a la derecha: para eso, intrusions() de la
    caja."""
    inner_x0, inner_y0, inner_x1, inner_y1 = inner_frame(width, height)
    top, right, bottom = (zone.box for zone in zones(width, height))
    caution_bottom = max(zone.box[3] for zone in caution_zones(width, height))
    return (inner_x0, max(inner_y0, top[3], caution_bottom), min(inner_x1, right[0]), min(inner_y1, bottom[1]))


def intrusions(box, width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """Las zonas que tapa siempre Instagram y que toca una caja (x0, y0, x1, y1) y, si sale del cuadro sin el aire,
    la del borde. Las de precaución van aparte: cautions()."""
    touched = [zone for zone in zones(width, height) if _overlaps(box, zone.box)]
    inner_x0, inner_y0, inner_x1, inner_y1 = inner_frame(width, height)
    x0, y0, x1, y1 = box
    if x0 < inner_x0 or y0 < inner_y0 or x1 > inner_x1 or y1 > inner_y1:
        touched.append(edge_zone(width, height))
    return touched


def cautions(box, width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """Las zonas de precaución que toca una caja (x0, y0, x1, y1)."""
    return [zone for zone in caution_zones(width, height) if _overlaps(box, zone.box)]


def stands_out(text_height, weight, accent, frame_height=FRAME_SIZE[1]):
    """¿Un texto con ese alto de tinta (en píxeles de un cuadro de frame_height de alto), ese grosor (WEIGHTS, o
    None si no se sabe) y de color (accent) o blanco se distingue de la interfaz de Instagram? Es lo que pide la zona
    de precaución. Guido: «si me pones una palabra o frase grande, con buen grosor, […] incluso si me la pones en
    blanco, también se ve. Pero si además de eso me lo pones en otro color como amarillo o rojo, no importa si se
    tapa»."""
    height = text_height * FRAME_SIZE[1] / frame_height
    if accent:
        return height >= CAUTION_ACCENT_MIN_HEIGHT_PX
    return weight in THICK_WEIGHTS and height >= CAUTION_WHITE_MIN_HEIGHT_PX
