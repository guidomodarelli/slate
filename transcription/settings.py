"""Parámetros de la transcripción precisa. Cambiarlos acá, no en el código."""
import os

from repo_paths import REPO_FOLDER, TRANSCRIPTION_FOLDER

TOOL_NAME = "Transcripción precisa"
TOOL_VERSION = "1.0.0"
# Modo agente: TRANSCRIBE_AGENT=1 lo fuerza y =0 lo apaga; si no, se detecta por las variables de cada agente
AGENT_OVERRIDE_VARIABLE = "TRANSCRIBE_AGENT"
AGENT_ENVIRONMENT_SIGNALS = (("AI_AGENT", None), ("CLAUDECODE", "1"), ("CODEX_SESSION_ID", None),
                             ("CODEX_THREAD_ID", None), ("HERMES_AGENT", "true"))

# Tramos que se le pasan al modelo: siempre cortados en un silencio de verdad, nunca adentro de una palabra.
# El kit usaba tramos de 12 s cortados donde «bajaba el volumen», y así partió «profesión» en EXEN6302.
# Se mantiene el largo del kit: con tramos de 20 o 30 s el modelo cambia palabras dudosas («ver» → «dar») y no
# mejora el resto (comparado en EXEN6302 con 12, 20 y 30 s).
MIN_CHUNK_SECONDS = 4.0
MAX_CHUNK_SECONDS = 12.0
MIN_BOUNDARY_SILENCE_SECONDS = 0.20

# Tiempos de cada palabra a partir de la voz medida (ventanas de 10 ms del análisis de verification/).
# Para ubicar las palabras, las «s» cuentan desde +22 dB de agudos sobre la habitación (para cortar en silencio
# alcanza con +12): en EXEN6302 las «s» dan +30 a +38 dB y una inhalación +17 como mucho. Con +12, la inhalación de
# 14,14–14,38 s pasaba a ser el principio de «Vamos» y el verificador marcaba como malo un corte que estaba bien.
SPEECH_SIBILANT_EXCESS_DB = 22.0
# En una habitación muy silenciosa una inhalación sube tanto como una «s» (X3: +28 a +33 dB en IMG_4554, que tomaba
# la de 24,06 s como el principio de «Podés»). Lo que las separa es dónde está la energía (BREATH_MAX_TILT_DB, en
# verification/thresholds.py, el mismo criterio que el verificador). Solo cuenta un tramo de solo agudos de al menos
# esto: las inhalaciones duran desde 0,08 s; una «f», una «j» o una «h» aspirada, hasta 0,05 s («fuente,» y «Harness»
# de IMG_4554), y son parte de la palabra.
SPEECH_BREATH_MIN_SECONDS = 0.08
VOICE_GAP_TOLERANCE_SECONDS = 0.08   # una «t», una «p» o una «c» apagan la voz un instante sin terminar la palabra
MAX_END_EXTENSION_SECONDS = 0.50     # cuánto se sigue la voz después del fin que da el modelo
MAX_ONSET_DELAY_SECONDS = 0.45       # cuánto después del inicio que da el modelo puede arrancar la voz
MIN_ONSET_RUN_SECONDS = 0.03         # un chasquido de labios no es el arranque de una palabra
ONSET_LEAD_SECONDS = 0.05            # aire antes del arranque medido, para no comerse una consonante suave
MIN_WORD_SECONDS = 0.08              # el modelo trabaja en cuadros de 80 ms
# Después de una pausa, el modelo a veces pone la primera palabra (o dos) en el silencio de antes de la voz (Q3: «No»
# de EXEN6302 a 25,80 s con la voz a las 26,06; «En el» de IMG_4554 a 138,98 s con la voz a las 139,46). Esas
# palabras se corren hasta la voz si arranca a no más de esto del inicio que dio el modelo, y nunca más de tantas
# palabras seguidas: más lejos, la voz ya no es de ellas.
MAX_EARLY_SHIFT_SECONDS = 0.80
MAX_EARLY_WORDS = 3
# If the shifted words do not fit in the voice with MIN_WORD_SECONDS each, they shrink down to this before falling back
# to the model's times: «¿Qué le» in IMG_5086 is said in 0.14 s of voice and stayed on the breath before (1.04–1.52 s).
# A real short syllable («le», «a», «de») lasts 0.05–0.08 s.
MIN_SHARED_WORD_SECONDS = 0.05

# Confianza: por debajo de esto la palabra se lista como dudosa para revisarla en el borrador.
# Calibrado con EXEN6302: los errores reales dieron 0,41–0,83 («y» de relleno, «usar», «Nueva formas»).
DOUBTFUL_CONFIDENCE = 0.85
TIME_DECIMALS = 2
CONFIDENCE_DECIMALS = 2

# Archivos
TEXT_SUFFIX = ".txt"
TEMPORARY_SUFFIX = ".tmp"
REPO_GLOSSARY = os.path.join(TRANSCRIPTION_FOLDER, "glossary.txt")
KIT_GLOSSARY_FILENAME = "glossary.txt"   # el nombre lo pone el kit, en ~/ekia/tools
PROFILES_FOLDER = os.path.join(REPO_FOLDER, "profiles")
PERSON_GLOSSARY_SUFFIX = ".glossary.txt"
PROJECT_FILENAME = "project.txt"
# Nombre anterior (hasta el 26/11/2026): se sigue leyendo para no romper los proyectos viejos
LEGACY_PROJECT_FILENAME = "proyecto.txt"
PROJECT_PERSON_KEY = "para"
PERSON_NAME_PATTERN = r"^[a-z0-9][a-z0-9_-]*$"

# Progreso en texto plano: una línea cada tanto en los trabajos largos (un podcast)
HEARTBEAT_SECONDS = 20.0

# Códigos de salida
EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_CANCELLED = 130
EXIT_TERMINATED = 143
