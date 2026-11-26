"""Parámetros del corte del crudo. Cambiarlos acá, no en el código."""
import cutting_paths  # noqa: F401
from thresholds import MIN_LEAD_BEFORE_WORD_SECONDS, MIN_TAIL_AFTER_WORD_SECONDS  # noqa: E402

TOOL_NAME = "Corte del crudo"
TOOL_VERSION = "1.0.0"
# Modo agente: CUT_AGENT=1 lo fuerza y =0 lo apaga; si no, se detecta como en la transcripción
AGENT_OVERRIDE_VARIABLE = "CUT_AGENT"

# Nombres de lo que escribe (CLAUDE.md, «Antes de editar un video»): <crudo>_cut.mp4, .cuts.json, .words.json, .txt
CUT_SUFFIX = "_cut"
VIDEO_EXTENSION = ".mp4"
TEMPORARY_SUFFIX = ".tmp"
TIME_DECIMALS = 2            # los tiempos de las palabras, como la transcripción
SEGMENT_DECIMALS = 4         # los tramos de la lista de cortes, como las listas anteriores (6.9333)

# Dónde va cada corte (segundos). El verificador exige aire antes y después de cada palabra (thresholds.py).
# El inicio de la primera palabra ya trae 0,05 s de aire antes de la voz medida (transcription/settings.py): con
# 0,05 s más, el tramo arranca ~0,1 s antes de que se escuche la voz («arrancar en el primer cuadro en el que se
# escucha la voz», skill editar-reels) y sin restos de la frase anterior.
IN_LEAD_SECONDS = 0.05
MIN_IN_LEAD_SECONDS = MIN_LEAD_BEFORE_WORD_SECONDS
# Después de la última palabra: el aire que el verificador da por seguro sin mirar la voz (Q2 del registro: con la
# transcripción precisa se puede recalibrar). Si lo que sigue en el crudo llega antes, se corta en el silencio.
OUT_TAIL_SECONDS = MIN_TAIL_AFTER_WORD_SECONDS
MIN_OUT_TAIL_SECONDS = 0.03
# Distancia mínima a cualquier otro sonido (la palabra anterior, una muletilla, la siguiente)
NEIGHBOR_GUARD_SECONDS = 0.02
# Fundido de audio en cada borde de tramo, siempre en silencio (skill editar-reels: ~12 ms)
FADE_SECONDS = 0.012

# Tramos por texto: «¿Te pasó [2]» elige la segunda vez que aparece
OCCURRENCE_PATTERN = r"\[(\d+)\]\s*$"
CONTEXT_WORDS = 6

# Muletillas que el modelo no escribe: voz (sin contar respiraciones) entre dos palabras, de al menos este largo
MIN_FILLER_SECONDS = 0.12
FILLER_EDGE_MARGIN_SECONDS = 0.02

# Video del corte: H.264 de buena calidad (es un paso intermedio: el reel se vuelve a comprimir)
VIDEO_CODEC = "libx264"
VIDEO_CRF = 16
VIDEO_PRESET = "medium"
OUTPUT_PIXEL_FORMAT = "yuv420p"
AUDIO_CODEC = "aac"
AUDIO_BITRATE = "192k"
DEFAULT_FRAMES_PER_SECOND = 30
# Duración de la salida contra la de los tramos: un cuadro más el relleno del AAC
DURATION_TOLERANCE_SECONDS = 0.06

# HDR de los iPhone (HLG) o PQ: leídos tal cual a rgb24 quedan lavados (IMG_4554: 37 % menos saturación, la cara
# 43 % menos). Se pasan a SDR bt709 con el tonemap «hable» y blanco de referencia de 203 nits (ITU-R BT.2408).
HDR_TRANSFERS = ("arib-std-b67", "smpte2084")
HDR_REFERENCE_WHITE_NITS = 203
TONEMAP_FILTER = (f"zscale=t=linear:npl={HDR_REFERENCE_WHITE_NITS},format=gbrpf32le,zscale=p=bt709,"
                  "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=" + OUTPUT_PIXEL_FORMAT)
SDR_COLOR_TAGS = {"colorspace": "bt709", "color_primaries": "bt709", "color_trc": "bt709", "color_range": "tv"}

# Pausas del corte (S3): lo que no se toca y cómo se bajan las respiraciones (cutting/quiet_pauses.py)
WORD_GUARD_SECONDS = 0.06      # margen alrededor de cada palabra, de la voz y de una «s» pegada a la voz
BREATH_MIN_SECONDS = 0.08      # una respiración dura de 0,15 a 0,6 s; menos que esto no vale la pena tocarlo
PAUSE_FADE_SECONDS = 0.02      # fundido de cada cambio de nivel (con 40 ms las respiraciones cortas quedaban 8–13 dB arriba)
STFT_SECONDS = 0.02            # cuadro de la STFT con la que se bajan las respiraciones (1024 muestras a 48 kHz)
BREATH_SPECTRUM_SMOOTHING_HZ = 200   # la ganancia por frecuencia se suaviza: sin «ruido musical»
BREATH_TIME_SMOOTHING_FRAMES = 3     # y en el tiempo (3 cuadros de 5 ms de salto)
BREATH_ROOM_HEADROOM_DB = 3.0        # margen sobre el promedio del fondo, para no cavar un agujero en el ruido
MIN_ROOM_FRAMES = 10           # cuadros de pausa sin respiración para conocer el ruido de la habitación

# Códigos de salida
EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_CANCELLED = 130
EXIT_TERMINATED = 143
