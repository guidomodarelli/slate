"""Parámetros del corte del crudo. Cambiarlos acá, no en el código."""
import cutting_paths  # noqa: F401
from thresholds import MIN_END_TAIL_SECONDS, MIN_LEAD_BEFORE_WORD_SECONDS, MIN_TAIL_AFTER_WORD_SECONDS  # noqa: E402

TOOL_NAME = "Corte del crudo"
TOOL_VERSION = "1.0.0"
# Modo agente: CUT_AGENT=1 lo fuerza y =0 lo apaga; si no, se detecta como en la transcripción
AGENT_OVERRIDE_VARIABLE = "CUT_AGENT"

# Nombres de lo que escribe (AGENTS.md, «Antes de editar un video»): <crudo>_cut.mp4, .cuts.json, .words.json, .txt
CUT_SUFFIX = "_cut"
VIDEO_EXTENSION = ".mp4"
TEMPORARY_SUFFIX = ".tmp"
TIME_DECIMALS = 2            # los tiempos de las palabras, como la transcripción
SEGMENT_DECIMALS = 4         # los tramos de la lista de cortes, como las listas anteriores (6.9333)

# Where each cut goes (seconds). Tight cuts by default (Guido, 03/12/2026: «los reels son dinámicos […] se
# soluciona con hacer cortes más al ras»): before, each join left ~0.1 s before the voice and 0.30 s after the last
# word, ~0.4 s of air per join (almost 9 s out of 81 in a reel of 23 clips).
# Before the voice: the air is measured from where the voice starts (the voice mask of the precise transcription, the
# same one that places the words), not from the start of the word, which already carries ONSET_LEAD_SECONDS (0.05 s)
# of margin. Measured on «2 Crudos/skill» (28 words after a pause): the voice starts 0.05 s after the start of the
# word (median and p90). 0.05 s is the transcription's margin so a soft consonant is not cut, and it stays above the
# minimum the verifier asks for (MIN_LEAD_BEFORE_WORD_SECONDS = 0.04).
TIGHT_LEAD_BEFORE_VOICE_SECONDS = 0.05
# After the last word: with the precise transcription the end of the word is where the voice fades out (Q2 of the
# improvements log: 28 of 29 pauses, at most 0.06 s later). On «2 Crudos/skill» whatever sounds after the end (the tail
# of an «s», a remnant of voice) fades out at most 0.07 s later in the 28 pauses: 0.10 s always lands in silence.
TIGHT_TAIL_AFTER_WORD_SECONDS = 0.10
# --loose: the air used before 03/12/2026, for a podcast or a slower video. 0.10 s before the voice is what 0.05 s
# before the start of the word gave; 0.30 s after, the air the verifier takes as safe without looking.
LOOSE_LEAD_BEFORE_VOICE_SECONDS = 0.10
LOOSE_TAIL_AFTER_WORD_SECONDS = MIN_TAIL_AFTER_WORD_SECONDS
# The minimum accepted for --lead and --tail (and the floor of any cut)
MIN_LEAD_BEFORE_VOICE_SECONDS = MIN_LEAD_BEFORE_WORD_SECONDS
MIN_OUT_TAIL_SECONDS = 0.03
MAX_AIR_SECONDS = 2.0
# If the verifier's cut check still hears the voice at a border (a long «s», an untranscribed word), the border moves
# one frame at a time toward the silence, up to this from the voice: beyond it the verifier no longer looks at the
# voice (MIN_TAIL_AFTER_WORD_SECONDS), so more is never needed to keep every word whole.
MAX_EDGE_SHIFT_SECONDS = MIN_TAIL_AFTER_WORD_SECONDS
# Air at the end of the video (the last segment of a clip without --continues): the minimum of the verifier's «Final»
# check plus an explicit margin, so the last word keeps that minimum after every rounding on the way to the reel. On
# reel «skill» (03/12/2026) exactly MIN_END_TAIL_SECONDS (0.15 s) became 0.149 s after join_clips.py (60 fps) and the
# kinetic render (25 fps), and the verifier failed. The losses add up: a fraction of a frame when the clips are joined
# and when the reel is rendered at the slowest reel frame rate, and up to 0.005 s when the cut's transcription is
# rounded to TIME_DECIMALS (0.533333 s → 0.53, Codex on PR #40). The target margin covers them with room to spare
# (almost 4 frames at 25 fps), and the 0.30 s it gives also lets the final question breathe and the music fade out.
# When the raw goes on too soon after the last word (another word, a breath), the end may come closer, but never under
# the verifier's minimum plus one frame of the slowest reel frame rate.
SLOWEST_REEL_FRAMES_PER_SECOND = 25
ENDING_AIR_MARGIN_SECONDS = 0.15
ENDING_TAIL_AFTER_WORD_SECONDS = MIN_END_TAIL_SECONDS + ENDING_AIR_MARGIN_SECONDS
MIN_ENDING_TAIL_AFTER_WORD_SECONDS = MIN_END_TAIL_SECONDS + 1 / SLOWEST_REEL_FRAMES_PER_SECOND
# How the air is written in the «opciones» of the cut list
AIR_TIGHT = "al_ras"
AIR_LOOSE = "suelto"
AIR_CUSTOM = "a_medida"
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

# Pausas del corte (S3 y S1): lo que no se toca y cómo se bajan respiraciones y fondo (cutting/quiet_pauses.py)
WORD_GUARD_SECONDS = 0.06      # margen alrededor de cada palabra, de la voz y de una «s» pegada a la voz
BREATH_MIN_SECONDS = 0.08      # una respiración dura de 0,15 a 0,6 s; menos que esto no vale la pena tocarlo
PAUSE_FADE_SECONDS = 0.02      # fundido de cada cambio de nivel (con 40 ms las respiraciones cortas quedaban 8–13 dB arriba)
STFT_SECONDS = 0.02            # cuadro de la STFT con la que se bajan las respiraciones (1024 muestras a 48 kHz)
BREATH_SPECTRUM_SMOOTHING_HZ = 200   # la ganancia por frecuencia se suaviza: sin «ruido musical»
BREATH_TIME_SMOOTHING_FRAMES = 3     # y en el tiempo (3 cuadros de 5 ms de salto)
BREATH_ROOM_HEADROOM_DB = 3.0        # margen sobre el promedio del fondo, para no cavar un agujero en el ruido
MIN_ROOM_FRAMES = 10           # cuadros de pausa sin respiración para conocer el ruido de la habitación

# Fondo de las pausas y A/B de la voz (S1). Guido escuchó el A/B/C/D el 26/11/2026 y eligió la D («usa la D»): el
# fondo de las pausas 8 dB más bajo y arnndn al 50 %. Es lo de siempre en cutting/cut.py.
DEFAULT_BACKGROUND_DB = 8.0
DEFAULT_DENOISER = "arnndn_50"
NO_DENOISER = "ninguno"            # --quitar-ruido ninguno: sin reductor
AB_TRIAL_BACKGROUND_DB = 8.0   # cuánto baja el fondo en las variantes «pausas» del A/B (cutting/voice_ab.py)
AB_DEFAULT_SECONDS = 15.0
# El filtro de graves que se descartó (S1: Guido escuchó el A/B el 26/11/2026, «igual o peor»). Queda solo como
# referencia de un cambio de timbre que se oye, en voice_ab.py (variante graves_100).
VOICE_HIGHPASS_FILTER = "highpass=f=100:poles=2"

# Reductores de ruido de FFmpeg (S1, cutting/denoisers.py)
AFFTDN_NOISE_REDUCTION_DB = 20      # con EXEN6302, 30 o 40 no bajan más que 20 (ni bajando el piso residual)
MIN_NOISE_SAMPLE_SECONDS = 0.4      # pausa mínima para que afftdn aprenda el ruido
ANLMDN_STRENGTH = 0.001
AFWTDN_SIGMA = 0.01
# Los reductores entregan el audio corrido (medido con EXEN6302: afftdn 25 ms, arnndn 10 ms, anlmdn 8 ms): se mide
# contra el original y se corrige, si no los fundidos de las pausas caerían corridos y el audio se adelantaría al video
MAX_DENOISER_DELAY_SECONDS = 0.05
DELAY_PROBE_SECONDS = 1.0
MIN_DELAY_PROBE_SECONDS = 0.05      # con menos audio que esto no se mide el desfase (se toma 0)
# RNNoise (arnndn): el modelo no tiene licencia declarada, así que no va al repo. Vive en el home, lo instala
# cutting/install_models.py (una vez por compu) y se comprueba su sha256 antes de usarlo. Fuente fija: el commit
# 0fda24c de github.com/richardpl/arnndn-models (std.rnnn, blob 2c940d1, 302 903 bytes).
ARNNDN_MODEL_VARIABLE = "SLATE_ARNNDN_MODEL"
ARNNDN_MODEL_FOLDER = "~/.slate/models/arnndn"
ARNNDN_MODEL_FILENAME = "std.rnnn"
ARNNDN_MODEL_SHA256 = "6b8943dc4a9b6b24425873992a44f29c0577503276456af46a8854774faeb294"
ARNNDN_MODEL_URL = ("https://raw.githubusercontent.com/richardpl/arnndn-models/"
                    "0fda24c46d78f0207d820bb970fbe85c1971b39c/std.rnnn")
ARNNDN_MODEL_BYTES = 302903
MODEL_DOWNLOAD_TIMEOUT_SECONDS = 60

# Unir piezas ya renderizadas (cutting/join_pieces.py): un gancho y el cuerpo de un video con varios ganchos grabados
# (AGENTS.md, «Videos con varios ganchos»). El cuerpo se renderiza una vez y se une a cada gancho.
JOIN_TOOL_NAME = "Unir piezas"
JOIN_TOOL_VERSION = "1.0.0"
JOIN_VIDEO_CRF = 18                # se vuelve a comprimir una sola vez: casi sin pérdida (el motor usa 20)
JOIN_AUDIO_SAMPLE_RATE = 48000
JOIN_FRAME_TOLERANCE = 2           # cuadros de diferencia aceptados entre el layout de una pieza y su video
JOIN_ID_PREFIX = "p"               # ids del layout sin número (raros): «p2-<id>» en la pieza 2
JOIN_BACKUP_SUFFIX = ".anterior"   # con --force, el reel de antes se aparta así hasta que el nuevo quedó entero
# How long each piece lasts in the video, in the multi-source cuts list: the exact frames (1/60 s = 0.016667)
PIECE_DURATION_DECIMALS = 6
# A piece whose length in the video differs from what its segments add up to by more than this (the frame conversion
# made it longer) keeps the multi-source form, which carries its real length: well under one frame at 60 fps
SAME_LENGTH_TOLERANCE_SECONDS = 0.001

# Joining already cut clips (cutting/join_clips.py): a reel recorded as many separate clips (one clip per sentence,
# different takes). Every clip at the same frame rate and its sound exactly as long as its picture.
CLIPS_TOOL_NAME = "Unir clips"
CLIPS_TOOL_VERSION = "1.0.0"
CLIPS_AUDIO_SAMPLE_RATE = 48000
# A piece with the picture of another video (--picture POSICION VIDEO final): the take that ends this margin before the
# end of that video (the last frame of an iPhone is sometimes the one of the button that stops the recording)
PICTURE_END_MARGIN_SECONDS = 0.05
PICTURE_FROM_END = "final"

# Códigos de salida
EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_CANCELLED = 130
EXIT_TERMINATED = 143
