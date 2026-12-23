"""Constantes del estilo kinético (inspirado en la referencia de zache.fs): lienzo, paleta, tipografías y tiempos.

El lienzo, el volumen y los grosores de letra son contratos con el verificador: salen de verification/reel_contracts.py.
"""
import math

import kinetic_paths  # noqa: F401  (suma verification/, donde están los contratos con el verificador)
from reel_contracts import REEL_HEIGHT, REEL_WIDTH, WEIGHT_BOLD, WEIGHT_HEAVY, WEIGHT_REGULAR

# El lienzo es el formato del reel
CANVAS_WIDTH = REEL_WIDTH
CANVAS_HEIGHT = REEL_HEIGHT
CANVAS_SIZE = (CANVAS_WIDTH, CANVAS_HEIGHT)
FRAMES_PER_SECOND = 25
ANALYSIS_SIZE = (540, 960)
TRACKING_SIZE = (270, 480)

# Paleta
WHITE = (255, 255, 255)
YELLOW = (255, 208, 0)
RED = (206, 22, 30)
INK = (22, 22, 26)
UI_BACKGROUND = (236, 238, 241)
UI_BACKGROUND_EDGE = (214, 217, 222)
UI_SECONDARY_TEXT = (128, 133, 142)
UI_META_PILL = (222, 224, 228)
FOLDER_BACK = (66, 152, 226)
FOLDER_FRONT_TOP = (124, 198, 250)
FOLDER_FRONT_BOTTOM = (86, 172, 240)
PATH_RED = (222, 36, 28)
PHONE_BODY = (24, 24, 28)
PHONE_EDGE = (156, 160, 168)
PARCHMENT_DARK = (128, 88, 46)
PARCHMENT_LIGHT = (232, 198, 142)
PARCHMENT_LAND = (138, 96, 50)
PARCHMENT_INK = (74, 46, 22)
LEAK_HIGHLIGHT = (255, 246, 200)
LEAK_YELLOW = (255, 206, 50)
LEAK_ORANGE = (246, 120, 28)
LEAK_STROKE = (228, 86, 24)
# Interfaz tipo red social (genérica, sin logos)
FOLLOW_BLUE = (0, 149, 246)
FOLLOW_BLUE_PRESSED = (0, 112, 196)
SOCIAL_LIGHT_GREY = (239, 239, 239)
SOCIAL_GREY_TEXT = (115, 115, 115)
SOCIAL_DIVIDER = (219, 219, 219)
# La misma interfaz en modo oscuro (como se ve el Instagram de Guido).
SOCIAL_DARK_BACKGROUND = (0, 0, 0)
SOCIAL_DARK_TEXT = (245, 245, 245)
SOCIAL_DARK_GREY_TEXT = (168, 168, 168)
SOCIAL_DARK_FIELD = (38, 38, 38)
SOCIAL_DARK_DIVIDER = (38, 38, 38)
# Escena «analizando»
ANALYSIS_BACKGROUND_TOP = (8, 12, 20)
ANALYSIS_BACKGROUND_BOTTOM = (16, 24, 38)
ANALYSIS_TEXT_DIM = (64, 86, 110)
ANALYSIS_TEXT_BRIGHT = (120, 200, 170)
ANALYSIS_SCAN = (110, 230, 255)

# Tipografías: el papel de cada una; fonts.py busca el archivo en Windows, Mac o Linux (arialbd.ttf, «Arial Bold.ttf»…).
# Grotesca ~ Helvetica Bold, pesada ~ Helvetica Black, serif ~ Times.
FONT_GROTESK = "grotesk"
FONT_HEAVY = "heavy"
FONT_SERIF = "serif"
FONT_UI = "ui"
FONT_UI_BOLD = "ui_bold"
FONT_MONO = "mono"
FONT_UI_SEMIBOLD = "ui_semibold"
# Emojis a color (para textos reales que los usan, como la bio de Instagram).
FONT_EMOJI = "emoji"

# El grosor de cada tipografía, como lo dice el layout («weight»: los nombres de reel_contracts.py, que lee el
# verificador): sirve para saber si un texto se distingue de la interfaz de Instagram.
FONT_WEIGHTS = {FONT_HEAVY: WEIGHT_HEAVY, FONT_GROTESK: WEIGHT_BOLD, FONT_SERIF: WEIGHT_REGULAR}
# Un color es de acento (amarillo, rojo…, no blanco, gris ni negro) si su canal más alto le saca al más bajo al menos
# esto: el amarillo (255, 208, 0) saca 255 y el rojo (206, 22, 30), 184; el blanco y los grises, 0.
ACCENT_MIN_SATURATION = 64

GROTESK_TRACKING_EM = -0.06
HEAVY_TRACKING_EM = -0.035
SERIF_TRACKING_EM = -0.025
UI_TRACKING_EM = -0.01
STACK_LINE_ADVANCE_EM = 0.80
TITLE_LINE_GAP_EM = 0.14
# Espacio entre palabras: siempre este, en todo texto. Nunca se reparten palabras a lo ancho (regla de Guido).
WORD_SPACE_EM = 0.20

# Sombra y brillo del texto
TEXT_SHADOW_OPACITY = 0.60
TEXT_SHADOW_RADIUS_EM = 0.12
TEXT_GLOW_RADIUS_EM = 0.11
TEXT_GLOW_OPACITY = 0.55
TEXT_GLOW_CORE_RADIUS_EM = 0.035
TEXT_GLOW_CORE_OPACITY = 0.55
SPRITE_PADDING_EM = 0.62

# Animación de palabras y bloques
WORD_ENTRANCE_SECONDS = 0.16
# Los bloques de texto se dibujan adelantados lo que dura la entrada de una palabra: así cada palabra termina de entrar
# justo cuando empieza a sonar. Antes empezaba a entrar con la voz y quedaba en su lugar 0,16 s después (4 cuadros a
# 25 cps): en IMG_4554 Guido vio los textos desalineados con el audio. Se adelanta el bloque entero (entrada, reposo y
# salida), así la distancia entre un bloque y el siguiente no cambia. El karaoke (una palabra por vez) no se adelanta
# (WordBlock.lead_seconds) y los gráficos tampoco: sus toques ya van en el momento de la palabra.
TEXT_LEAD_SECONDS = WORD_ENTRANCE_SECONDS
ENTRANCE_DISTANCE_PX = 190
ENTRANCE_BLUR_PX = 120
SLAM_START_SCALE = 1.24
SLAM_BLUR_RADIUS_PX = 16
FADE_BLUR_RADIUS_PX = 9
BLOCK_EXIT_SECONDS = 0.16
EXIT_DROP_PX = 280
EXIT_BLUR_RADIUS_PX = 20
RECEDE_SECONDS = 0.24

# Transiciones
LIGHT_LEAK_RISE_SECONDS = 0.12
LIGHT_LEAK_FALL_SECONDS = 0.30
# Zoom blur on each side of a cut between angles and pixelate on a cut (back on 03/12/2026, Guido)
ZOOM_BLUR_FRAMES = 2
ZOOM_BLUR_STRENGTH = 0.075
ZOOM_BLUR_SAMPLES = 5
DEFOCUS_SECONDS = 0.40
DEFOCUS_MAX_RADIUS_PX = 28
PIXELATE_HALF_SECONDS = 0.10
PIXELATE_MAX_BLOCK_PX = 60

# Cámara virtual
FACE_SOURCE_POINT = (650, 650)
DEFAULT_PUSH_PER_SECOND = 0.010
EYE_SPAN_SOURCE_PX = 170
HAIR_ABOVE_EYES_SOURCE_PX = 375

# Video de salida (el grano fuerte hace que el archivo pese muchísimo: 5 → 314 MB en 37 s)
VIDEO_CRF = 20
GRAIN_STRENGTH = 2
# El volumen (-14 LUFS) se deja en dos pasadas con verification/loudness_normalization.py (M25): ver render.py
# El color de cada píxel depende solo de su valor: raster.color_table (kit) lo resuelve con una tabla. La viñeta depende
# del lugar, así que va aparte. COLOR_GRADE_FILTER es la misma apariencia como un solo filtro de FFmpeg.
COLOR_GRADE = ("eq=contrast=1.10:brightness=-0.03:saturation=0.86,"
               "curves=all='0/0 0.25/0.19 0.5/0.45 0.75/0.74 1/0.94',"
               "colorbalance=rs=0.03:bs=-0.03:rh=0.02:bh=-0.02")
VIGNETTE_ANGLE = math.pi / 4.6
COLOR_GRADE_FILTER = f"{COLOR_GRADE},vignette={VIGNETTE_ANGLE:.6f}"
