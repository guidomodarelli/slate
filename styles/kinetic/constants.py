"""Constantes del estilo kinético (inspirado en la referencia de zache.fs): lienzo, paleta, tipografías y tiempos."""
import os

CANVAS_WIDTH = 1080
CANVAS_HEIGHT = 1920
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

# Tipografías (Windows). Grotesca ~ Helvetica Bold, pesada ~ Helvetica Black, serif ~ Times.
WINDOWS_FONTS = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")
FONT_GROTESK = os.path.join(WINDOWS_FONTS, "arialbd.ttf")
FONT_HEAVY = os.path.join(WINDOWS_FONTS, "ariblk.ttf")
FONT_SERIF = os.path.join(WINDOWS_FONTS, "times.ttf")
FONT_UI = os.path.join(WINDOWS_FONTS, "segoeui.ttf")
FONT_UI_BOLD = os.path.join(WINDOWS_FONTS, "segoeuib.ttf")
FONT_MONO = os.path.join(WINDOWS_FONTS, "consola.ttf")
FONT_UI_SEMIBOLD = os.path.join(WINDOWS_FONTS, "seguisb.ttf")
# Emojis a color de Windows (para textos reales que los usan, como la bio de Instagram).
FONT_EMOJI = os.path.join(WINDOWS_FONTS, "seguiemj.ttf")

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
LOUDNESS_FILTER = "loudnorm=I=-14:TP=-1.5:LRA=11"
COLOR_GRADE_FILTER = ("eq=contrast=1.10:brightness=-0.03:saturation=0.86,"
                      "curves=all='0/0 0.25/0.19 0.5/0.45 0.75/0.74 1/0.94',"
                      "colorbalance=rs=0.03:bs=-0.03:rh=0.02:bh=-0.02,vignette=PI/4.6")
