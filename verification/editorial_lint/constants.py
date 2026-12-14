"""Umbrales del linter editorial de reels kinéticos. Cambiarlos acá, no en las reglas.

Cada umbral dice de dónde sale. Las mediciones son de los reels de «3 Editados» (14/12/2026):
  · POBRES (rechazados por Guido: «sé más creativo, más dinamismo, más vida»): Multitas-descargo/gancho-1 reel_v6 (22,8 s:
    solo 4 trazos de énfasis como gráficos, sin pixelado, todos los efectos sutiles) y reel_v8 (10 íconos de 130 a 237 px,
    sin escena grande, sin sonido fuerte).
  · RICOS (el estilo que aprobó Guido, el de #4): IMG_5167 reel_v2 (41,5 s: objetos pixel de 260 a 370 px, dos escenas
    pixel de 14 % del cuadro, 3 sonidos fuertes, 29 palabras de color).
  · INTERMEDIO: Edición autónoma/Entrega/auto-2d (íconos de 150 a 210 px, una escena de 18 %, todos los sonidos sutiles).
"""

# ── Formato ──
FRAME_AREA_PX = 1080 * 1920
MIN_LINT_SECONDS = 8.0          # un reel más corto que esto no tiene ritmo que medir (los de prueba del verificador)

# ── Ritmo: tramos sin ninguna ilustración, escena ni pixelado ──
# v6 pasó 22,8 s enteros sin ninguna; IMG_5167 (rico) tiene su tramo pelado más largo en 4,0 s (el arranque); auto-2d,
# uno de 10,3 s. A partir de 5 s la cara con subtítulos ya se siente quieta; de 8 s, abandonada.
BARE_STRETCH_WARN_SECONDS = 5.0
BARE_STRETCH_ERROR_SECONDS = 8.0

# ── Gráficos ──
# Tamaño del lado mayor de una ilustración en su mejor cuadro. En IMG_5167 las ilustraciones miden de 264 a 370 px
# (el que menos, el reloj de 264); en v8, de 130 a 237 px (a tamaño celu, un tercio: 43 a 79 px: «chiquitos»).
MIN_ILLUSTRATION_SIDE_PX = 250
# Si al menos esta parte de las ilustraciones es chica, es un error; si son menos, un aviso.
SMALL_ILLUSTRATION_ERROR_SHARE = 0.5
# Una escena grande ocupa al menos esta parte del cuadro en su mejor cuadro: IMG_5167 14 % y auto-2d 18 %; el mayor
# gráfico de v8, 2,5 %.
BIG_SCENE_MIN_AREA_SHARE = 0.10
# Desde esta duración la falta de una escena grande es un error; entre las dos, un aviso.
BIG_SCENE_ERROR_MIN_SECONDS = 15.0
BIG_SCENE_WARN_MIN_SECONDS = 10.0
# Un elemento «…-actor-N» es parte de una escena pixel (pixel_stage.py): se juntan en una sola ilustración
ACTOR_SUFFIX_PATTERN = r"^(?P<scene>.+)-actor-\d+$"
ACCENT_STROKE_ID_PREFIX = "accent-"

# ── Cámara ──
# Un salto del ancho de la cara de al menos esta fracción entre dos cuadros seguidos es un cambio de ángulo (en v6, los
# cortes dan de 1,43 a 1,55; el desplazamiento suave de la cámara, menos del 1 % por cuadro).
ANGLE_CUT_MIN_CHANGE = 0.12
# Cuántos planos de zoom distintos tiene que haber (agrupados con la misma tolerancia). v6, v8 y auto-2d usan 2 (ancho y
# cerrado); IMG_5167 usa 3 o más (370, 430 y 550 px de cara).
MIN_ZOOM_LEVELS = 3

# ── Texto ──
# Palabras de color (acento) cada 10 s: IMG_5167 7,0; v6 3,5; auto-2d 2,7.
MIN_ACCENT_WORDS_PER_10_SECONDS = 4.0
# Un título grande: la tinta de la palabra más alta de los primeros segundos mide al menos esto (el título de v6, 81 px)
HOOK_TITLE_MIN_HEIGHT_PX = 60
HOOK_TITLE_SECONDS = 1.0

# ── Arranque ──
# En los primeros segundos tiene que pasar algo que se vea o se oiga (una ilustración, un pixelado, un cambio de ángulo
# o un sonido medio o fuerte). v6: nada hasta los 2,9 s; v8: el martillo entra a 1,7 s.
HOOK_SECONDS = 2.0
# Un salto de ángulo en los primeros 0,3 s es el arranque desenfocado del motor, no un cambio de plano
HOOK_INTRO_IGNORED_SECONDS = 0.3

# ── Sonido ──
# Un reel largo sin ni un sonido fuerte (IMG_5167 tiene 3; v6 y v8, ninguno)
STRONG_SOUND_MIN_REEL_SECONDS = 15.0

# ── Transiciones: pixelado medido en el video ──
# El pixelado vacía el detalle fino durante ~5 cuadros: la energía de los bordes horizontales de un cuadro (reducido a
# 270×480) cae a 0,31–0,49 de la mediana de los cuadros vecinos (v8, 7,24 s y 9,40 s). El zoom con desenfoque de un
# corte da 0,59–0,65 (v6, 13,68 s) y no cuenta. Un pixelado vuelve a la normalidad a los 3 cuadros.
PIXELATE_ANALYSIS_SIZE = (270, 480)
PIXELATE_MAX_RATIO = 0.55
PIXELATE_RECOVERED_MIN_RATIO = 0.8
PIXELATE_RECOVERY_FRAMES = 3
PIXELATE_NEIGHBOR_FRAMES = 8
PIXELATE_IGNORED_START_SECONDS = 0.2     # el arranque desenfocado del motor
PIXELATE_MIN_REEL_SECONDS = 15.0

# ── Excepciones por pieza: «excepcion: <id de la regla> | <motivo>» en project.txt ──
EXCEPTION_KEY = "excepcion"
EXCEPTION_SEPARATOR = "|"
PROJECT_FILES = ("project.txt", "proyecto.txt")
PROJECT_SEARCH_LEVELS = 3                # la carpeta del reel y dos más arriba (gancho-1 → Multitas-descargo)
STYLE_KEY = "estilo"
KINETIC_STYLE = "kinetic"
