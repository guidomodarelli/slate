"""Zonas de un reel que tapa Instagram cuando se mira en pantalla completa, y el área segura para el contenido.

Lo usan el verificador (para avisar si un texto o un gráfico cae debajo de los botones) y el motor kinético (para
ubicar textos y gráficos adentro del área segura). Todo está en píxeles de un reel de 1080×1920; con otro tamaño se
escala en proporción. Las cajas son (x0, y0, x1, y1) con x1 e y1 exclusivos.

Qué tapa Instagram (pantalla completa en un iPhone):
  · arriba, la barra de «Reels» con la cámara;
  · a la derecha, la columna de íconos: me gusta, comentar, compartir, guardar, el menú y el disco del audio;
  · abajo, el usuario con «Seguir», la descripción, el audio y, debajo, la barra de navegación.
Además, un aire en los cuatro bordes para que el contenido no quede pegado al borde (pedido de Guido, 26/11/2026).

Fuentes (no hay una medida oficial de Instagram para los reels comunes; Meta solo publica la de los anuncios):
  · Meta, Ads Guide de Reels de Instagram: dejar libre más o menos el 14 % de arriba, el 35 % de abajo y el 6 % de
    cada costado → https://www.facebook.com/business/ads-guide/update/image/instagram-reels y
    https://www.facebook.com/business/help/980593475366490 . De acá salen la barra de arriba (14 % ≈ 270 px) y el
    aire de los bordes (6 % ≈ 65 px). El 35 % de abajo es para anuncios (suman el botón de la llamada a la acción).
  · Medidas de la pantalla de Reels comunes (consultadas el 26/11/2026): abajo 420 px (Ignite Social Media,
    https://www.ignitesocialmedia.com/content-creation/what-are-the-safe-zones-for-tiktoks-and-instagram-reels/ ;
    Lilach Bullock, https://www.lilachbullock.com/instagram-reels-safe-zone/ ); la columna de íconos ocupa 227 px a
    la derecha desde los 1040 px hacia abajo (Krumzi, https://www.krumzi.com/tools/safe-zone-checker/instagram-reels ,
    medida sobre la pantalla actual de Reels; otras fuentes dan 120–130 px: se usa la más grande).
  · Pantallas más altas que 9:16 (el iPhone 17 Pro Max es 19,5:9): Meta puede agrandar el video hasta llenar la
    pantalla, recortando los costados, o poner barras (HopperHQ, https://www.hopperhq.com/blog/instagram-reel-size/ ).
    No se encontró una fuente que diga cuál pasa en un iPhone: el aire de 65 px cubre un recorte de hasta 65 px por
    costado. Pendiente medirlo con una captura del iPhone de Guido (registro de mejoras, V4).

La barra de arriba NO sale de las fuentes: es elección de Guido (26/11/2026, mirando la v8, donde «NO IMPORTA» quedaba
detrás de la cabeza): «achicá el margen capaz que un 50 %, el de arriba». Va la mitad del 14 % del Ads Guide: 135 px.
Sigue pendiente medir en su iPhone cuánto ocupan de verdad «Reels» y la cámara (V4).
"""
from dataclasses import dataclass

FRAME_SIZE = (1080, 1920)
EDGE_MARGIN_PX = 65                 # 6 % de 1080: el aire de los costados que pide Meta, en los cuatro bordes
TOP_BAR_HEIGHT_PX = 135             # la barra de «Reels» y la cámara: la mitad del 14 % de Meta, elección de Guido
BOTTOM_CAPTION_HEIGHT_PX = 420      # usuario, descripción, audio y la barra de navegación
RIGHT_BUTTONS_WIDTH_PX = 227        # me gusta, comentar, compartir, guardar, menú y audio
RIGHT_BUTTONS_TOP_PX = 1040         # donde empieza la columna de íconos
# Lo más que el motor puede meter un texto en la barra de arriba, a propósito, para que una palabra detrás de la cabeza
# se lea (regla de Guido, 26/11/2026): hasta el aire del borde, nunca más arriba (con la barra de 135 px, 70 px). El
# motor sube lo justo: si con la barra nueva ya se lee, no entra en ella. Sin medir en su iPhone (V4).
TOP_BAR_TRADEOFF_MAX_PX = TOP_BAR_HEIGHT_PX - EDGE_MARGIN_PX


# El grosor de un texto, como lo dice el layout del motor («weight»: el de su tipografía)
WEIGHT_HEAVY, WEIGHT_BOLD, WEIGHT_REGULAR = "heavy", "bold", "regular"
WEIGHTS = (WEIGHT_HEAVY, WEIGHT_BOLD, WEIGHT_REGULAR)


@dataclass(frozen=True)
class Zone:
    """Una parte del cuadro: name (identificador), label (cómo se le dice a la persona) y box (x0, y0, x1, y1)."""
    name: str
    label: str
    box: tuple


TOP_BAR = Zone("top_bar", "la barra de arriba de Instagram (Reels y la cámara)", (0, 0, FRAME_SIZE[0], TOP_BAR_HEIGHT_PX))
RIGHT_BUTTONS = Zone("right_buttons", "la columna de íconos de la derecha (me gusta, comentar, compartir, guardar y audio)",
                     (FRAME_SIZE[0] - RIGHT_BUTTONS_WIDTH_PX, RIGHT_BUTTONS_TOP_PX, FRAME_SIZE[0], FRAME_SIZE[1]))
BOTTOM_CAPTION = Zone("bottom_caption", "la parte de abajo de Instagram (usuario, descripción, audio y navegación)",
                      (0, FRAME_SIZE[1] - BOTTOM_CAPTION_HEIGHT_PX, FRAME_SIZE[0], FRAME_SIZE[1]))
ZONES = (TOP_BAR, RIGHT_BUTTONS, BOTTOM_CAPTION)
EDGE_ZONE_NAME = "edge"
EDGE_ZONE_LABEL = f"el aire de {EDGE_MARGIN_PX} px de los bordes"


def _scale(box, width, height):
    """Una caja de 1080×1920 llevada a otro tamaño de cuadro (redondeada a píxeles enteros)."""
    scale_x, scale_y = width / FRAME_SIZE[0], height / FRAME_SIZE[1]
    x0, y0, x1, y1 = box
    return (round(x0 * scale_x), round(y0 * scale_y), round(x1 * scale_x), round(y1 * scale_y))


def _overlaps(first, second):
    """¿Las dos cajas comparten algún píxel? (x1 e y1 exclusivos)"""
    return first[0] < second[2] and second[0] < first[2] and first[1] < second[3] and second[1] < first[3]


def zones(width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """Las zonas de Instagram para un cuadro de ese tamaño."""
    return tuple(Zone(zone.name, zone.label, _scale(zone.box, width, height)) for zone in ZONES)


def edge_zone(width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """El aire de los bordes como zona: su box es el cuadro entero y se toca al salir del rectángulo interior."""
    return Zone(EDGE_ZONE_NAME, EDGE_ZONE_LABEL, (0, 0, width, height))


def inner_frame(width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """El cuadro sin el aire de los bordes."""
    margin_x, margin_y = _scale((EDGE_MARGIN_PX, EDGE_MARGIN_PX, 0, 0), width, height)[:2]
    return (margin_x, margin_y, width - margin_x, height - margin_y)


def safe_area(width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """El rectángulo más grande donde el contenido no toca ninguna zona ni el aire de los bordes.

    Va de la barra de arriba hasta la parte de abajo y, a lo ancho, hasta la columna de íconos. Arriba de esa
    columna (antes de RIGHT_BUTTONS_TOP_PX) se puede llegar más a la derecha: para eso, intrusions() de la caja."""
    inner_x0, inner_y0, inner_x1, inner_y1 = inner_frame(width, height)
    top, right, bottom = (zone.box for zone in zones(width, height))
    return (inner_x0, max(inner_y0, top[3]), min(inner_x1, right[0]), min(inner_y1, bottom[1]))


def intrusions(box, width=FRAME_SIZE[0], height=FRAME_SIZE[1]):
    """Las zonas que toca una caja (x0, y0, x1, y1): las de Instagram y, si sale del cuadro sin el aire, la del borde."""
    touched = [zone for zone in zones(width, height) if _overlaps(box, zone.box)]
    inner_x0, inner_y0, inner_x1, inner_y1 = inner_frame(width, height)
    x0, y0, x1, y1 = box
    if x0 < inner_x0 or y0 < inner_y0 or x1 > inner_x1 or y1 > inner_y1:
        touched.append(edge_zone(width, height))
    return touched
