"""Umbrales del verificador de reels. Cambiarlos acá, no en el código de los chequeos."""
import os

# Los contratos con el corte y el motor (tamaño del reel, volumen objetivo, nombres y claves de la lista de cortes, la
# transcripción y el layout) viven en reel_contracts.py. Se re-exportan con los nombres de siempre para quien todavía
# los importa de acá (transcription/transcriber.py toma WORDS_SUFFIX).
from reel_contracts import (CUTS_MANIFEST_SUFFIX, LAYOUT_SCHEMA, LAYOUT_SUFFIX, LEGACY_CUTS_MANIFEST_SUFFIX,  # noqa: F401
                            MANIFEST_SEGMENTS_KEY, MANIFEST_SOURCE_KEY, MANIFEST_TRANSCRIPTION_KEY,
                            MANIFEST_UNVERIFIABLE_KEY, TARGET_LOUDNESS_LUFS, WORDS_SUFFIX)
from reel_contracts import REEL_SIZE as EXPECTED_SIZE  # noqa: F401

KIT_FOLDER = os.path.expanduser("~/ekia")
KIT_BIN = os.path.join(KIT_FOLDER, "bin")
FFMPEG = os.path.join(KIT_BIN, "ffmpeg.exe" if os.name == "nt" else "ffmpeg")
FFPROBE = os.path.join(KIT_BIN, "ffprobe.exe" if os.name == "nt" else "ffprobe")

# Formato (el tamaño del reel, EXPECTED_SIZE, es REEL_SIZE de reel_contracts.py)
MIN_DURATION_SECONDS = 1.0
WARN_FILE_MEGABYTES = 100
MAX_FILE_MEGABYTES = 200

# Volumen: cuánto se puede alejar el reel del objetivo (TARGET_LOUDNESS_LUFS, de reel_contracts.py)
LOUDNESS_TOLERANCE_LU = 2.5

# Sound of the kinetic engine (<reel>.sound.json, sound_checks.py). Guido, 03/12/2026: "I feel it's missing something"
# and he chose "Many, without covering the voice": back to an effect on every appearance and every cut, each one measured
# against the voice, plus optional background music. Every level is the loudest 50 ms window of the sound minus the loud
# parts of the voice (the 90th percentile of its 50 ms windows), as the engine measures it in the mix.
# No effect is louder than the voice: the engine places a strong one at 0 dB, so 0.5 dB only absorbs the rounding of
# the measurement (and an effect cut at the start or end of the reel, which can only come out quieter).
EFFECT_MAX_ABOVE_VOICE_DB = 0.5
# Interface effects (pop, tick, click, soft_whoosh, chime) stay under the voice: the engine places them at -12 dB
# (subtle) or -6 dB (medium), and they never reach -5 dB. With "La cocina" v2 (30/11/2026) pops at +8.9 dB covered it.
INTERFACE_MAX_ABOVE_VOICE_DB = -5.0
# The "booms" (impact, whoosh) have no cap on how many or how often since 03/12/2026: only two that step on each other
# are an error. An impact rings for ~0.5 s (its body decays in 0.22 s), so a second one inside that window muddies the
# first instead of landing on its own word or cut.
BOOM_MIN_GAP_SECONDS = 0.5
# Background music sits well under the voice: while you talk, at least MUSIC_MAX_ABOVE_VOICE_DB under its loud parts
# (the engine places it at -20 dB by default; broadcast practice keeps music 15 to 25 dB under dialogue so consonants
# stay clear), and in the pauses, where the engine lifts it a little (+5 dB), never closer than
# MUSIC_MAX_PAUSE_ABOVE_VOICE_DB.
MUSIC_MAX_ABOVE_VOICE_DB = -15.0
MUSIC_MAX_PAUSE_ABOVE_VOICE_DB = -10.0

# Análisis de la voz
ANALYSIS_SAMPLE_RATE = 16000
ENERGY_WINDOW_SECONDS = 0.01
ENERGY_SMOOTHING_WINDOWS = 3
NOISE_FLOOR_PERCENTILE = 10
SILENCE_MARGIN_DB = 6.0
WORD_DECAY_DB = 10.0
# «Suena la voz» = la banda de la voz o la de las «s» sube por encima del tono de la habitación.
# Calibrado con EXEN6302: la voz da +11/+12 dB en su banda; la «s» cortada de «profesión» (v2) +32 dB en agudos;
# un golpe grave después de «trabajar» solo +8 dB en la banda de voz (y +16 dB en graves, que no cuentan).
SPECTRUM_FRAME_SAMPLES = 512
VOICE_BAND_HZ = (150, 1000)
SIBILANT_BAND_HZ = (2500, 7000)
# Donde suena una inhalación y casi nada una «s» (X3): medido en EXEN6302 e IMG_4554, una inhalación tiene entre 1 y
# 2,5 kHz tanto o más que en los agudos (de −1,8 a +9 dB respecto de la banda de las «s»); una «s», de 8 a 28 dB menos
BREATH_BAND_HZ = (1000, 2500)
# Un tramo de solo agudos es una inhalación si sus agudos (2,5–7 kHz) no le sacan más que esto a la banda de 1–2,5 kHz.
# Por tramo, como lo mide el analizador: las inhalaciones dan −3 dB o menos; las «s», +5,6 dB o más.
BREATH_MAX_TILT_DB = 0.0
# Una inhalación pegada a la voz se reconoce por el timbre si dura al menos esto (X4). Una «f», una «j» o la «h» de
# «Harness» también tienen la energía abajo, pero duran hasta 0,05 s en las dos grabaciones; las inhalaciones pegadas,
# de 0,15 a 0,24 s. Se deja más margen que en la transcripción: acá, tomar una consonante por una respiración dejaría
# pasar un corte que se la come.
BREATH_MIN_TIMBRE_SECONDS = 0.12
VOICE_EXCESS_DB = 9.0
SIBILANT_EXCESS_DB = 12.0

# Respiraciones en los bordes de un tramo (Q1): una inhalación suena en los agudos como una «s» (+12 a +30 dB sobre la
# habitación) y casi nada en la banda de la voz, pero no está pegada a la voz de la palabra: entre las dos hay un
# silencio. Medido en EXEN6302 e IMG_4554 (audit/benchmarks/verifier_margins.py y el registro de mejoras, Q1):
#   · la «s» del final de una palabra arranca hasta 0,07 s después de la voz («técnicos.» en EXEN6302); las
#     respiraciones después de hablar, desde 0,17 s (IMG_4554, 96,6 s) → más de 0,12 s de silencio = respiración;
#   · la «s» o la consonante del principio de una palabra llega a la voz con hasta 0,04 s de silencio; las
#     respiraciones antes de hablar dejan desde 0,06 s (IMG_4554, 21,3 y 44,3 s) → 0,05 s o más = respiración.
# Por el nivel, una respiración pegada a la voz (sin silencio en el medio) no se distingue de una «s» larga; por el
# timbre sí (X4: BREATH_MAX_TILT_DB y BREATH_MIN_TIMBRE_SECONDS, solo en el verificador). Si no llega a esa duración,
# se sigue contando como voz: es mejor marcar de más que dejar pasar una palabra cortada.
# Ruido de la habitación (S2): cuánto tiene que estar la voz del crudo sobre el tono de la habitación (mediana del
# volumen con voz menos el piso). EXEN6302 da 12 dB (se oye el ruido en las pausas) e IMG_4554, 26 dB.
MIN_ROOM_MARGIN_DB = 20.0

MIN_SUSTAINED_VOICE_SECONDS = 0.03
BREATH_SEARCH_SECONDS = 0.50
BREATH_PAUSE_AFTER_VOICE_SECONDS = 0.12
BREATH_PAUSE_BEFORE_VOICE_SECONDS = 0.05

# Real voice (reel «skill», 03/12/2026): a mouth noise, a click or a breath rises over the room as much as a soft
# consonant, but stays far below the voice. In IMG_5022 the mouth noise at 1.57–1.87 s (which the transcription took
# for «Con», leaving 0.45 s of silence inside the cut) reaches at most 23 dB below the voice's strong level, while the
# real voice starts 18 dB below and rises right away; in IMG_5053, IMG_5070 and IMG_5086 the noises before speaking
# stay 21 to 36 dB below. «Strong voice» is the voice band within STRONG_VOICE_RANGE_DB of the STRONG_VOICE_PERCENTILE
# percentile of the same raw file's voiced windows, sustained for at least MIN_SUSTAINED_VOICE_SECONDS. A sound counts
# as speech only if it has strong voice or is glued to it: a soft initial consonant (an «s», an «f», a «p») reaches the
# voice with less than BREATH_PAUSE_BEFORE_VOICE_SECONDS of silence, and the final «s» with up to
# BREATH_PAUSE_AFTER_VOICE_SECONDS (the same margins that separate an «s» from a breath, Q1).
STRONG_VOICE_PERCENTILE = 90
STRONG_VOICE_RANGE_DB = 20.0

# Long pauses at the joins (reel «skill», 03/12/2026: «el gancho tiene que ser lo más de corrido posible»). With tight
# cuts, a join leaves ~0.15–0.20 s between the voice on one side and the other's (0.10 s after the last word, 0.05 s
# before the voice and the rounding to frames); a natural pause inside a phrase lasts 0.10–0.25 s. More than 0.35 s is
# already heard as a gap (in «skill» there were joins of 0.4 to 0.9 s): it warns, with the second and the piece. Each
# side's voice is searched up to JOIN_SILENCE_SEARCH_SECONDS from the cut.
MAX_JOIN_SILENCE_SECONDS = 0.35
JOIN_SILENCE_SEARCH_SECONDS = 2.0

# Cortes: cuánto aire tiene que quedar alrededor de las palabras. Hasta MIN_TAIL_AFTER_WORD_SECONDS después del fin
# de la última palabra se mira si la voz sigue sonando; más allá, el corte se acepta sin mirar. Con la transcripción
# precisa la voz se apaga a más tardar 0,06 s después del fin (28 de 29 pausas de EXEN6302 e IMG_4554, Q2); se deja
# en 0,30 porque entre 0,06 y 0,30 s todavía aparecen palabras que la transcripción no escribió y respiraciones
# pegadas, y los proyectos viejos tienen el fin inventado de la transcripción del kit.
MIN_TAIL_AFTER_WORD_SECONDS = 0.30
MIN_LEAD_BEFORE_WORD_SECONDS = 0.04
CUT_PROBE_SECONDS = 0.04
# La «s» de un corte se mide en los 20 ms pegados al corte: una «s» que se apaga 20 ms antes ya no se corta. Con
# los 40 ms enteros, cortar 50 ms después del fin de «técnicos.» (la cola de la «s» termina 30 ms antes del corte)
# daba +12 dB de promedio y se marcaba.
CUT_SIBILANT_PROBE_SECONDS = 0.02
WORD_EDGE_TOLERANCE_SECONDS = 0.03

# Final del video: la última palabra tiene que sonar completa
ENDING_PROBE_SECONDS = 0.12
MIN_END_TAIL_SECONDS = 0.15

# Hoja de cuadros para revisar a ojo (espacios entre palabras, textos cortados): un cuadro por cada cambio de texto,
# 6 × 4 por página (una página es <reel>_frames.jpg; las siguientes, <reel>_frames_2.jpg…) y a lo sumo 4 páginas.
CONTACT_SHEET_COLUMNS = 6
CONTACT_SHEET_ROWS = 4
CONTACT_SHEET_TILE = (180, 320)
CONTACT_SHEET_MAX_TILES = 96
REVIEW_FOLDER = "review"
CONTACT_SHEET_SUFFIX = "_frames.jpg"

# Revisión como director (V10, review_sheets.py; los criterios están en AGENTS.md, «Revisión como director»).
# Hoja a tamaño celu: los mismos cuadros de la hoja de cuadros a 360 px de ancho (el ancho de un celular en puntos),
# 4 × 2 por página (1440 × 1280: se mira sin achicar) y a lo sumo 48.
PHONE_SHEET_TILE = (360, 640)
PHONE_SHEET_COLUMNS = 4
PHONE_SHEET_ROWS = 2
PHONE_SHEET_MAX_TILES = 48
PHONE_SHEET_SUFFIX = "_phone.jpg"
# Tiras de movimiento: 10 cuadros seguidos (0,4 s a 25 cps) desde 3 antes de cada momento de movimiento rápido, 6 tiras
# por página y a lo sumo 24. Un gráfico se mueve rápido desde 24 px por cuadro (en #4, el 99 % de los pasos de los
# gráficos y textos mide menos de 28; los objetos que vuelan a la carpeta, hasta 109). El recorte alrededor de un solo
# gráfico deja un margen del 60 % de su tamaño a cada lado y mide al menos 360 px de ancho del reel.
MOTION_STRIP_FRAMES = 10
MOTION_STRIP_LEAD_FRAMES = 3
MOTION_STRIP_TILE = (150, 267)
MOTION_STRIPS_PER_PAGE = 6
MOTION_MAX_STRIPS = 24
MOTION_SHEET_SUFFIX = "_motion.jpg"
FAST_MOTION_PX_PER_FRAME = 24
MOTION_CROP_MARGIN_RATIO = 0.6
MOTION_CROP_MIN_WIDTH_PX = 360

# La lista de cortes (<reel>.cuts.json), la transcripción del reel (<reel>.words.json, la deja reel.py del kit al lado
# del reel) y el layout (<reel>.layout.json) se llaman como dice reel_contracts.py.

# Dónde dibuja el motor cada texto, gráfico y la cara (<reel>.layout.json, V3). Las zonas de Instagram están en
# instagram_zones.py. Un problema cuenta si dura al menos MIN_LAYOUT_ISSUE_SECONDS: más que la transición más larga
# del motor kinético (RECEDE_SECONDS = 0,24 s; las entradas y salidas duran 0,16 s), así una palabra que entra desde
# afuera o se cruza con otra mientras sale no se marca.
MIN_LAYOUT_ISSUE_SECONDS = 0.30
OUT_OF_FRAME_TOLERANCE_PX = 2
ZONE_TOLERANCE_PX = 4
# Dos textos encimados: la parte común es al menos esta fracción de la caja más chica. Dos líneas bien apiladas del
# motor (0,80 em de avance) con una «j» o una «y» arriba y una mayúscula con tilde abajo ya comparten hasta el 36 % de
# sus cajas de tinta sin que se toque la tinta (medido con Arial Bold, Arial Black y Times); media línea de avance da
# alrededor del 70 %.
TEXT_OVERLAP_RATIO = 0.50
# Un texto tapa la cara si cubre al menos esta fracción de la caja de la cara (salvo que vaya detrás de la persona)
FACE_COVER_RATIO = 0.25
# Un texto de adelante que cruza la franja de los ojos (reel_contracts.eye_band_box) tapa la cara aunque sea una línea
# finita que no llegue al FACE_COVER_RATIO: es un error. Guido (15/12/2026): «hay una parte del texto que me tapa la
# cara» (el descargo de Multitas: dos líneas finas sobre los ojos, del 10 al 18 % de la caja). Un roce de unos píxeles
# no cuenta: la caja del texto tiene que meterse al menos esta parte de la altura de la franja.
EYE_BAND_MIN_OVERLAP_RATIO = 0.25
# Un gráfico (un objeto pixel, el robotito) tapa la cara si cubre al menos esta fracción del óvalo de la cara (la
# elipse adentro de su caja: las esquinas de la caja no son cara), en cualquier cuadro (Guido, 27/11/2026: «hay ciertos
# pixel art que me tapan la cara»). Con el 2 % no cuenta un roce de unos píxeles en el borde del óvalo; en el gancho 3
# de #4 (reel_h3_v5, con la caja de la cara de su layout, de antes de M18) el informe pixel que Guido marcó tapaba el
# 14 % del óvalo y la lupa, el 8 %. El motor kinético usa el mismo umbral para avisar antes de dibujar
# (face_avoidance.py).
GRAPHIC_FACE_COVER_RATIO = 0.02
# Filas con que se mide qué parte del óvalo de la cara tapa una caja
FACE_OVAL_ROWS = 64
# Reglas del estilo kinético que se pueden medir (E1): una escena gráfica se tiene que poder entender (el «level up»
# dura más de un segundo; dos relojes en el segundo de una frase no se leen) y no se repite en el mismo video.
MIN_GRAPHIC_SECONDS = 1.0
REPEATED_SCENE_GAP_SECONDS = 2.0
# Palabras de una misma línea con huecos grandes («usá la IA para» repartida a lo ancho en la v4): el espacio normal
# entre palabras es ≈ 0,3 em de tinta a tinta y la caja de tinta de una línea mide ≈ 0,7 em de alto.
SAME_LINE_OVERLAP_RATIO = 0.60
MAX_WORD_GAP_HEIGHTS = 1.0
# Texto detrás de la persona (regla de Guido, 26/11/2026: «si la palabra nunca se va a ver, podés comer un poco de
# margen»): una palabra se lee si se ve al menos esta parte de su tinta durante MIN_READABLE_SECONDS seguidos. Lo usan el
# chequeo «Legible» y el motor kinético (legibility.py), que sube o pasa adelante lo que no se lee nunca.
READABLE_VISIBLE_FRACTION = 0.75
MIN_READABLE_SECONDS = 0.5
