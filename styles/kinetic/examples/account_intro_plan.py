"""Plan de ejemplo del estilo kinético: «Presentación de la cuenta» de Guido (EXEN6302, la v7 publicada).

Es el plan real de ese reel escrito en el formato nuevo: las palabras se eligen por texto (no por número) y los cortes
salen de la lista de cortes. Sirve de molde para el plan de un reel nuevo:
  1. Copialo a la carpeta del proyecto («3 Editados/<proyecto>/reel_plan.py»).
  2. En «Archivos del reel» apuntá a tu video cortado, su transcripción y la ficha de Instagram de la persona.
  3. Escribí las frases tal como se dicen en tu video (SCRIPT.phrase) y elegí las palabras dentro de cada frase.
Si una frase no aparece, aparece dos veces o una palabra no está en su frase, el plan falla enseguida y dice qué hay.

Desde el 30/11/2026 (Guido, con «La cocina» v2) el ejemplo ya no es igual a la v7 publicada en el sonido y los cortes:
sin destellos. Desde el 03/12/2026 (Guido: «siento como que le falta algo») vuelven el pixelado y el zoom con
desenfoque en los cortes y un efecto de sonido en cada corte y en cada aparición, cada uno medido para que nunca suene
más fuerte que la voz (ver «Sonido», abajo). La música de fondo es opcional: KINETIC_EXAMPLE_MUSIC apunta a un tema.

La transcripción y la lista de cortes de este ejemplo están versionadas al lado (account_intro.words.json y
account_intro.cuts.json): el plan se puede armar y probar sin el video. Para renderizarlo hace falta el video cortado
de EXEN6302 (KINETIC_EXAMPLE_VIDEO, o «3 Editados/EXEN6302/EXEN6302_corte_v3.mp4» dentro del repo).

Uso:
  python account_intro_plan.py                      renderiza el reel (KINETIC_EXAMPLE_OUTPUT o reel_ejemplo.mp4)
  python account_intro_plan.py cuadros 1.5 8.2 ...  saca cuadros sueltos (png) para revisar el diseño
"""
import os
import sys
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_FROM_ROOT = os.path.join("styles", "kinetic")


def find_repo_root(start):
    """La carpeta del repo (la que tiene styles/kinetic), buscando hacia arriba desde start: anda igual con el plan en
    styles/kinetic/examples/ que copiado a «3 Editados/<proyecto>/reel_plan.py»."""
    folder = start
    while not os.path.isdir(os.path.join(folder, ENGINE_FROM_ROOT)):
        parent = os.path.dirname(folder)
        if parent == folder:
            raise SystemExit(f"reel_plan: no encontré la carpeta del repo (la que tiene {ENGINE_FROM_ROOT}) arriba de "
                             f"«{start}»: el plan tiene que estar adentro de la carpeta de trabajo")
        folder = parent
    return folder


ROOT = find_repo_root(HERE)
ENGINE = os.path.join(ROOT, ENGINE_FROM_ROOT)
EXAMPLES = os.path.join(ENGINE, "examples")
sys.path.insert(0, ENGINE)

from constants import INK, RED, WHITE, YELLOW  # noqa: E402
from effects import Pixelate  # noqa: E402
from framing import FramingTimeline, face_framing  # noqa: E402
from overlays import FollowTap, LevelUpBurst, RobotRun, RobotTeach, RobotWave, StopwatchSpin  # noqa: E402
from render import ReelPlan, render, render_stills  # noqa: E402
from safe_layout import (SAFE_BOTTOM, SAFE_CENTER_X, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, UPPER_CENTER_X,  # noqa: E402
                         UPPER_RIGHT, keep_inside, pin)
from scenes import (AnalysisScene, DocumentDrop, FolderScene, IntroWindowScene, MapCard, MapScene,  # noqa: E402
                    PhoneScene, TalkingScene)
from reel_contracts import SOUND_LEVEL_MEDIUM, SOUND_LEVEL_STRONG, SOUND_LEVEL_SUBTLE  # noqa: E402
from sound import peak_sound  # noqa: E402
from text_layers import (Recede, TitleLine, WordBlock, WordSpec, build_karaoke, build_stack,  # noqa: E402
                         build_title)
from transcript import CutList, Transcript  # noqa: E402
from typography import GROTESK_ON_LIGHT, SERIF  # noqa: E402
from ui_elements import ProfileFlowScreen, ProfileFlowTimes, load_instagram_profile  # noqa: E402

# ---------------------------------------------------------------- archivos del reel
PROJECT = os.path.join(ROOT, "3 Editados", "EXEN6302")
VIDEO_PATH = os.environ.get("KINETIC_EXAMPLE_VIDEO", os.path.join(PROJECT, "EXEN6302_corte_v3.mp4"))
WORDS_PATH = os.path.join(EXAMPLES, "account_intro.words.json")        # en un proyecto: <crudo>_cut.words.json
CUTS = CutList.load(os.path.join(EXAMPLES, "account_intro.cuts.json"))  # en un proyecto: CutList.load_for(VIDEO_PATH)
PROFILE_PATH = os.path.join(ROOT, "assets", "guido", "instagram", "profile.json")
OUTPUT_PATH = os.environ.get("KINETIC_EXAMPLE_OUTPUT", os.path.join(os.path.dirname(VIDEO_PATH), "reel_ejemplo.mp4"))
STILLS_FOLDER = os.environ.get("CUADROS_DIR", os.path.join(os.path.dirname(OUTPUT_PATH), "frames_ejemplo"))
PROPER_NAMES = {"guido": "Guido"}

# Centro de los ojos en el crudo a los 6,6 s (para arrancar el seguimiento).
EYE_TRACKING_START = (6.6, (654, 639))
# Dónde está la cara en el crudo: los encuadres la llevan al lugar pedido. Con otra grabación, medila con «cuadros»
# (o usá el centro de los ojos de EYE_TRACKING_START).
FACE_POINT = (650, 650)
Shot = face_framing(FACE_POINT)

# ---------------------------------------------------------------- zona segura de Instagram
# Todo va adentro de safe_area() (verification/instagram_zones.py): ni la barra de arriba, ni la columna de íconos,
# ni la descripción de abajo, y con aire en los bordes. Arriba de los íconos (hasta ICONS_TOP) se llega hasta UPPER_RIGHT.
UPPER_WIDTH = UPPER_RIGHT - SAFE_LEFT
SAFE_WIDTH = SAFE_RIGHT - SAFE_LEFT
TITLE_GLOW_ALLOWANCE = 40           # el brillo y la sombra de la letra salen un poco del ancho pedido
UPPER_TITLE_WIDTH = UPPER_WIDTH - TITLE_GLOW_ALLOWANCE
LOWER_TITLE_WIDTH = SAFE_WIDTH - TITLE_GLOW_ALLOWANCE

# ---------------------------------------------------------------- lo que se dice, frase por frase
SCRIPT = Transcript.load(WORDS_PATH)
QUESTION = SCRIPT.phrase("¿Te imaginás todo lo que podrías hacer en tu trabajo si aprendieras a aprovechar la "
                         "inteligencia artificial?")
HELLO = SCRIPT.phrase("Hola, soy Guido y en esta cuenta te voy a enseñar a usar la inteligencia artificial para "
                      "potenciar tu trabajo.")
CONTENT = SCRIPT.phrase("Vamos a ver herramientas, consejos y ejemplos prácticos para que puedas ser más productivo, "
                        "hacer más en menos tiempo y descubrir nuevas formas de trabajar.")
ANYONE = SCRIPT.phrase("No importa qué te dediques ni si tenés conocimientos técnicos.")
IDEA = SCRIPT.phrase("La idea es que puedas aplicar lo que aprendamos acá en tu propia profesión.")
CLOSING = SCRIPT.phrase("Así que si querés llevar tu trabajo al siguiente nivel, seguime.")

# Los cortes del video: cada uno es el que cae justo antes de la frase que empieza después.
CUT_HELLO = CUTS.before(HELLO)
CUT_CONTENT = CUTS.before(CONTENT)
CUT_DO_MORE = CUTS.before(CONTENT.span("hacer más en menos"))
CUT_NEW_WAYS = CUTS.before(CONTENT.span("nuevas formas"))
CUT_ANYONE = CUTS.before(ANYONE)
CUT_IDEA = CUTS.before(IDEA)
CUT_CLOSING = CUTS.before(CLOSING)

# Momentos que no son cortes, atados a la palabra que los marca.
MAP_END = CONTENT.span("para que puedas")[0].start - 0.17       # el mapa se va justo antes de «para que puedas ser»
FOLLOW_ANGLE = CLOSING["seguime"].start - 0.15                  # último «ángulo», antes de «seguime»


def say(word, color=WHITE, scale=1.0, text=None):
    """Palabra del video, fiel a lo que se dice (en minúscula y sin puntuación final, salvo «?»)."""
    return WordSpec(text if text is not None else word.display_text(PROPER_NAMES), word.start, color, scale)


def yellow(word, scale=1.0, text=None):
    return say(word, YELLOW, scale, text)


def ink(word, highlighted=False):
    """Palabra en negro para fondos claros; las clave llevan resaltador amarillo detrás."""
    spec = say(word, INK)
    spec.marker = YELLOW if highlighted else None
    return spec


def says(phrase, text, color=WHITE):
    """Las palabras de un tramo de la frase, cada una en su momento."""
    return [say(word, color) for word in phrase.span(text)]


# ---------------------------------------------------------------- cámara: «ángulos» de un mismo plano
# Con la zona segura, los títulos de arriba empiezan en SAFE_TOP (y = 215). En el primer ángulo y en «para potenciar» (sin texto
# abajo) la cara va 60–70 px más abajo que en la v7, para que la cabeza no tape la palabra fuerte que va detrás; en los
# ángulos con texto abajo no se baja, porque el texto quedaría sobre la boca.
TIMELINE = FramingTimeline([
    (0.00, Shot(1.08, 640, 760)),
    (QUESTION["todo"].start, Shot(1.30, 700, 790, rotation_deg=1.2)),
    (QUESTION["si"].start, Shot(1.44, 470, 850, rotation_deg=-1.2)),
    (QUESTION["la"].start, Shot(1.20, 600, 760)),
    (HELLO["para"].start, Shot(1.25, 590, 860)),
    (MAP_END, Shot(1.44, 470, 720, rotation_deg=-1.2)),
    (CUT_DO_MORE, Shot(1.12, 620, 560)),
    (CONTENT["y", 2].start, Shot(1.35, 720, 720, rotation_deg=1.2)),
    (CUT_ANYONE, Shot(1.22, 600, 820)),
    (ANYONE["ni"].start, Shot(1.32, 600, 840)),
    (CUT_CLOSING, Shot(1.44, 470, 720, rotation_deg=-1.2)),
    (CLOSING["llevar"].start, Shot(1.28, 700, 760, rotation_deg=1.2)),
    (FOLLOW_ANGLE, Shot(1.30, 580, 700, push_per_second=0.03)),
])

# ---------------------------------------------------------------- escenas
# En el celular: se busca tu cuenta, se entra a tu perfil real (en modo oscuro, como lo ves vos), se toca tu reel
# y sigue el video adentro. Este reel iba a ser su primera publicación: por eso muestra «1 publicación».
PROFILE = replace(load_instagram_profile(PROFILE_PATH), posts=1)
INSTAGRAM_HANDLE = PROFILE.handle
PROFILE_FLOW = ProfileFlowScreen(
    profile=PROFILE,
    cover_lines=(("usá la IA", WHITE), ("para potenciar", YELLOW)),
    caption="Te enseño a usar la IA para potenciar tu…",
    times=ProfileFlowTimes(typing_start=HELLO["y"].start + 0.04, typing_end=HELLO["cuenta"].start - 0.08,
                           result_show=HELLO["esta"].start + 0.08, result_tap=HELLO["cuenta"].start + 0.02,
                           profile_in=HELLO["cuenta"].start + 0.08, reel_tap=HELLO["usar"].start - 0.30,
                           reel_open_end=HELLO["usar"].start - 0.05),
    theme="oscuro",
)
# El celular entra entre los títulos (desde SAFE_TOP) y las palabras de abajo (que terminan en SAFE_BOTTOM).
PHONE_SCALE_SETTLED, PHONE_SCALE_HOLD = 0.62, 0.64
PHONE_CENTER = (540, 975)
PHONE_KARAOKE_HALF_HEIGHT = 40
PHONE_KARAOKE_ANCHOR = (540, SAFE_BOTTOM - PHONE_KARAOKE_HALF_HEIGHT)
PHONE_KARAOKE = HELLO.span("y en esta cuenta te voy a enseñar a usar la inteligencia artificial")
PHONE_HIGHLIGHTED_WORDS = (HELLO["cuenta"], HELLO["enseñar"], HELLO["inteligencia"], HELLO["artificial"])
# «nuevas formas de trabajar»: tres documentos caen adentro de la carpeta (sin tu cara).
NEW_WAYS = CONTENT.span("nuevas formas de trabajar")
DOCUMENT_DROPS = [DocumentDrop(NEW_WAYS["nuevas"].start + 0.02, "doc", -110, -8),
                  DocumentDrop(NEW_WAYS["formas"].start - 0.14, "pdf", 0, 4),
                  DocumentDrop(NEW_WAYS["de"].start - 0.18, "xls", 110, 10)]
FOLDER_ZOOM_START = CUT_ANYONE - 0.25
# Las escenas también van adentro de la zona segura (el render avisa si no): la carpeta y la tarjeta de «analizando» se
# centran en ella, como los textos de abajo (centradas en x 540 tocaban la columna de íconos), y la cámara del mapa
# para en «consejos» 20 px más a la izquierda (en x 40, la tarjeta quedaba pegada al borde izquierdo).
SCENE_CENTER_X = round(SAFE_CENTER_X)
FOLDER_CENTER = (SCENE_CENTER_X, 860)
MAP_TIPS_CAMERA_X = 20

LEARN_KARAOKE = build_karaoke([say(IDEA["lo"]), say(IDEA["que", 2]), say(IDEA["aprendamos"]), yellow(IDEA["acá"])],
                              anchor=(300, 690), size=66, end=IDEA["en"].start, style=SERIF, entrance="fade")

TOOLS, TIPS, EXAMPLES = CONTENT["herramientas"], CONTENT["consejos"], CONTENT["ejemplos"]
# La tarjeta de «analizando» sube un poco para dejar lugar a «en tu propia profesión» abajo de la zona segura.
ANALYSIS_CARD_CENTER = (SCENE_CENTER_X, 890)
SCENES = [
    TalkingScene(0.00, CUT_HELLO, TIMELINE),
    IntroWindowScene(CUT_HELLO, HELLO["y"].start, Shot(1.18, 760, 880), eye_boxes_start=HELLO["hola"].start + 0.05,
                     backdrop_radius=300),
    PhoneScene(HELLO["y"].start, HELLO["para"].start, Shot(1.15, 540, 760), [], center=PHONE_CENTER,
               scale_settled=PHONE_SCALE_SETTLED, scale_hold=PHONE_SCALE_HOLD, screen_renderer=PROFILE_FLOW),
    TalkingScene(HELLO["para"].start, CUT_CONTENT, TIMELINE),
    MapScene(CUT_CONTENT, MAP_END, parchment_size=(1300, 3800), seed=3,
             cards=[MapCard((640, 1000), (560, 700), -5, TOOLS.start - 0.12, Shot(1.60, 540, 900), "herramientas",
                            TOOLS.start),
                    MapCard((450, 1880), (560, 700), 4, TIPS.start - 0.12, Shot(1.35, 560, 860), "consejos", TIPS.start),
                    MapCard((630, 2760), (560, 700), -3, EXAMPLES.start - 0.12, Shot(1.15, 560, 820),
                            "ejemplos prácticos", EXAMPLES.start)],
             camera_keys=[(CUT_CONTENT, 110, 40), (TIPS.start - 0.36, 110, 40),
                          (TIPS.start - 0.02, MAP_TIPS_CAMERA_X, 900), (EXAMPLES.start - 0.36, MAP_TIPS_CAMERA_X, 900),
                          (EXAMPLES.start - 0.02, 150, 1780), (MAP_END, 160, 1840)],
             path_points=[(-60, 380), (640, 1000), (450, 1880), (630, 2760), (1360, 3500)],
             path_reveals=[(CUT_CONTENT + 0.04, TOOLS.start - 0.10), (TIPS.start - 0.45, TIPS.start - 0.10),
                           (EXAMPLES.start - 0.45, EXAMPLES.start - 0.10), (CONTENT["prácticos"].start, MAP_END)]),
    TalkingScene(MAP_END, CUT_NEW_WAYS, TIMELINE),
    FolderScene(CUT_NEW_WAYS, CUT_ANYONE, label_words=[(word.start, word.display_text()) for word in NEW_WAYS],
                caption="Trabajo", meta="con IA", click_time=NEW_WAYS["trabajar"].start + 0.02,
                open_time=NEW_WAYS["trabajar"].start + 0.08, zoom_start=FOLDER_ZOOM_START, documents=DOCUMENT_DROPS,
                center=FOLDER_CENTER),
    TalkingScene(CUT_ANYONE, CUT_IDEA, TIMELINE),
    AnalysisScene(CUT_IDEA, CUT_CLOSING,
                  cards=[MapCard(ANALYSIS_CARD_CENTER, (600, 780), -2.5, CUT_IDEA + 0.09, Shot(1.30, 560, 860),
                                 inner_blocks=LEARN_KARAOKE)]),
    TalkingScene(CUT_CLOSING, 60.0, TIMELINE),
]

# ---------------------------------------------------------------- textos sobre el lienzo
# El gancho es un título escrito (no lo que se dice), con sus propios tiempos.
HOOK_LINES = [
    TitleLine("serif", [WordSpec("usá", 0.12), WordSpec("la", 0.18), WordSpec("IA", 0.24), WordSpec("para", 0.30)],
              behind_subject=True),
    TitleLine("heavy", [WordSpec("potenciar", 0.42, YELLOW)], behind_subject=True),
    TitleLine("serif", [WordSpec("tu", 0.60), WordSpec("trabajo", 0.66)]),
]
HOOK_IMPACT = 0.42

RUN_START, RUN_END = CONTENT["para"].start + 0.18, CONTENT["productivo"].start - 0.14
# Cruza por la franja de abajo de la zona segura, donde todavía no entraron «más productivo».
RUN_HEIGHT = 170   # más chico que en la v7 (288): cruza entre «puedas ser» y el borde de abajo
STOPWATCH_START = CONTENT["menos"].start - 0.10
STOPWATCH_END = CONTENT["y", 2].start - 0.06
XP_STEP_TIMES = [word.start for word in CLOSING.span("llevar tu trabajo al siguiente")]
LEVEL_UP_REACH_ABOVE = 216
# El botón «Seguir» va abajo de la zona segura con una manito más chica que en la v7 (230): así no tapa la boca.
FOLLOW_HAND_HEIGHT = 170
FOLLOW_REACH_BELOW = 260     # lo que baja la manito (al tocar y al irse) por debajo del centro del botón   # lo que sube el «LEVEL UP!» con sus estrellas por encima del centro de la barra

# 11 – 13 s: «para potenciar tu trabajo»; «tu trabajo» más grande, porque el robotito de profe lo toca con su puntero.
POTENCIAR_TITLE = build_title([TitleLine("serif", [say(HELLO["para"])], behind_subject=True),
                               TitleLine("heavy", [yellow(HELLO["potenciar"])], behind_subject=True),
                               TitleLine("serif", says(HELLO, "tu trabajo"), size=112)], max_width=UPPER_TITLE_WIDTH,
                              heavy_max_size=190, serif_size=76)
POTENCIAR_END = CUT_CONTENT - 0.05
POTENCIAR_BLOCK = pin(WordBlock(POTENCIAR_TITLE, anchor=(UPPER_CENTER_X, SAFE_TOP), end=POTENCIAR_END, exit_style="blur"),
                      top=SAFE_TOP, center_x=UPPER_CENTER_X)
POTENCIAR_ANCHOR = POTENCIAR_BLOCK.anchor
YOUR_WORK_STARTS = (HELLO["tu"].start, HELLO["trabajo"].start)
YOUR_WORK = [placed for placed in POTENCIAR_TITLE if placed.start in YOUR_WORK_STARTS]
YOUR_WORK_RIGHT = POTENCIAR_ANCHOR[0] + max(placed.center_x + placed.width / 2 for placed in YOUR_WORK)
YOUR_WORK_MIDDLE = POTENCIAR_ANCHOR[1] + sum(placed.center_y for placed in YOUR_WORK) / len(YOUR_WORK)
TEACH_TARGET = (YOUR_WORK_RIGHT + 12, YOUR_WORK_MIDDLE + 26)
TEACH_START = HELLO["para"].start + 0.42
# El robotito profe se para abajo a la derecha de «tu trabajo» (en la v7, 750 px abajo del ancla del título).
TEACH_FOOT_BELOW_TITLE = 750
TEACH_FOOT_FROM_RIGHT = 120  # el robotito entero queda antes del aire del borde derecho

TEXT_BLOCKS = [
    # 0 – 6 s: gancho arriba («POTENCIAR» detrás de la cabeza, «tu trabajo» adelante) y la pregunta apilada abajo
    pin(WordBlock(build_title(HOOK_LINES, max_width=UPPER_TITLE_WIDTH, heavy_max_size=190, serif_size=76),
                  anchor=(UPPER_CENTER_X, SAFE_TOP), end=CUT_HELLO - 0.10, exit_style="blur"),
        top=SAFE_TOP, center_x=UPPER_CENTER_X),
    WordBlock(build_stack([[say(QUESTION["te"])], [say(QUESTION["imaginás"])]], size=168, align="left", tilt_deg=3,
                          entrances=("from_right", "from_below")),
              anchor=(60, 1080), end=QUESTION["si"].start - 0.06, exit_style="blur",
              recede=Recede(QUESTION["todo"].start - 0.02, (64, 560), 0.46)),
    pin(WordBlock(build_stack([says(QUESTION, "todo lo que"), says(QUESTION, "podrías hacer"),
                               says(QUESTION, "en tu") + [yellow(QUESTION["trabajo"], 1.18)]],
                              size=116, align="left", tilt_deg=3), anchor=(SAFE_LEFT, SAFE_TOP),
                  end=QUESTION["si"].start - 0.04, exit_style="drop"), left=SAFE_LEFT, bottom=SAFE_BOTTOM),
    pin(WordBlock(build_stack([says(QUESTION, "si aprendieras"), [say(QUESTION["a"]), yellow(QUESTION["aprovechar"], 1.12)]],
                          size=112, align="right", tilt_deg=-3,
                          entrances=("from_left", "from_below", "from_right", "from_below")),
              anchor=(SAFE_RIGHT, SAFE_TOP), end=QUESTION["la"].start - 0.02, exit_style="drop"),
        right=SAFE_RIGHT, bottom=SAFE_BOTTOM),
    pin(WordBlock(build_stack([[say(QUESTION["la"], scale=0.7)], [yellow(QUESTION["inteligencia"])],
                               [yellow(QUESTION["artificial"])]], size=146, align="center",
                              entrances=("from_below", "from_right", "from_left")), anchor=(SAFE_CENTER_X, SAFE_TOP),
                  end=CUT_HELLO - 0.08, exit_style="blur"), center_x=SAFE_CENTER_X, bottom=SAFE_BOTTOM),
    # 6 – 8 s: presentación en la ventana, con el robotito saludando abajo del nombre
    WordBlock(build_stack([says(HELLO, "hola, soy"), [yellow(HELLO["guido"], 1.42)]], size=76, align="left",
                          entrances=("from_left", "from_left", "from_below")), anchor=(SAFE_LEFT, 770),
              end=HELLO["y"].start - 0.02, exit_style="cut"),
    RobotWave(HELLO["hola"].start, HELLO["y"].start - 0.04, foot=(250, 1480), height=390),
    # 8 – 11 s: títulos arriba del celular (negro con resaltador) y cada palabra abajo
    pin(WordBlock(build_title([TitleLine("heavy", [ink(HELLO["esta"])]), TitleLine("heavy", [ink(HELLO["cuenta"], True)])],
                          max_width=UPPER_TITLE_WIDTH, heavy_max_size=170, on_light_background=True), anchor=(UPPER_CENTER_X, SAFE_TOP),
              end=HELLO["te"].start - 0.02, exit_style="cut"),
        top=SAFE_TOP, center_x=UPPER_CENTER_X),
    pin(WordBlock(build_title([TitleLine("heavy", [ink(word) for word in HELLO.span("te voy a")]),
                           TitleLine("heavy", [ink(HELLO["enseñar"], True)])],
                          max_width=UPPER_TITLE_WIDTH, heavy_max_size=170, on_light_background=True), anchor=(UPPER_CENTER_X, SAFE_TOP),
              end=HELLO["a", 2].start - 0.02, exit_style="cut"),
        top=SAFE_TOP, center_x=UPPER_CENTER_X),
    pin(WordBlock(build_title([TitleLine("heavy", [ink(word) for word in HELLO.span("a usar la")]),
                           TitleLine("heavy", [ink(HELLO["inteligencia"], True)]),
                           TitleLine("heavy", [ink(HELLO["artificial"], True)])], max_width=UPPER_TITLE_WIDTH, heavy_max_size=170,
                          on_light_background=True), anchor=(UPPER_CENTER_X, SAFE_TOP),
              end=HELLO["para"].start - 0.22, exit_style="blur"),
        top=SAFE_TOP, center_x=UPPER_CENTER_X),
    *build_karaoke([ink(word, highlighted=word in PHONE_HIGHLIGHTED_WORDS) for word in PHONE_KARAOKE],
                   anchor=PHONE_KARAOKE_ANCHOR, size=72, end=HELLO["para"].start - 0.22, style=GROTESK_ON_LIGHT),
    # 11 – 13 s: «para potenciar tu trabajo» («POTENCIAR» detrás de la cabeza, «tu trabajo» adelante)
    POTENCIAR_BLOCK,
    # El robotito pixel de profe aparece al costado y toca «tu» y «trabajo» con su puntero.
    RobotTeach(TEACH_START, YOUR_WORK_STARTS, POTENCIAR_END, foot=(UPPER_RIGHT - TEACH_FOOT_FROM_RIGHT, POTENCIAR_ANCHOR[1] + TEACH_FOOT_BELOW_TITLE),
               height=336, target=TEACH_TARGET, side="left"),
    # 13 – 17 s: mapa con tarjetas
    pin(WordBlock(build_title([TitleLine("serif", says(CONTENT, "vamos a ver"))], max_width=700, serif_size=96),
                  anchor=(UPPER_CENTER_X, SAFE_TOP), end=TIPS.start - 0.40, exit_style="blur"),
        top=SAFE_TOP, center_x=UPPER_CENTER_X),
    # 17 – 19 s: el robotito pixel cruza corriendo abajo mientras dice «para que puedas ser», antes de «más productivo»
    pin(WordBlock(build_stack([says(CONTENT, "para que"), says(CONTENT, "puedas ser"), [say(CONTENT["más", 1])],
                           [yellow(CONTENT["productivo"], 1.2)]], size=112, align="right", tilt_deg=-3,
                          entrances=("from_left", "from_below", "from_right", "from_below")),
              anchor=(SAFE_RIGHT, SAFE_TOP), end=CUT_DO_MORE - 0.05, exit_style="drop"),
        right=SAFE_RIGHT, bottom=SAFE_BOTTOM),
    RobotRun(RUN_START, RUN_END, ground_y=SAFE_BOTTOM, height=RUN_HEIGHT),
    # 19 – 21.6 s
    pin(WordBlock(build_title([TitleLine("serif", says(CONTENT, "hacer más en")),
                               TitleLine("heavy", [yellow(CONTENT["menos"])]), TitleLine("heavy", [yellow(CONTENT["tiempo"])])],
                              max_width=LOWER_TITLE_WIDTH, heavy_max_size=200, serif_size=80),
                  anchor=(SAFE_CENTER_X, SAFE_TOP), end=STOPWATCH_END, exit_style="blur"),
        center_x=SAFE_CENTER_X, bottom=SAFE_BOTTOM),
    # «menos tiempo»: cronómetro pixel al costado de la cabeza, con la aguja cada vez más rápida
    StopwatchSpin(STOPWATCH_START, STOPWATCH_END, center=(UPPER_RIGHT - 160, 610), pixel_size=8),
    pin(WordBlock(build_stack([[say(CONTENT["y", 2])], [yellow(CONTENT["descubrir"])]], size=150, align="left",
                              tilt_deg=3, entrances=("from_right", "from_below")), anchor=(SAFE_LEFT, SAFE_TOP),
                  end=CUT_NEW_WAYS - 0.02, exit_style="cut"), left=SAFE_LEFT, bottom=SAFE_BOTTOM),
    # 23 – 27 s: «no importa…» detrás de la cabeza, y abajo lo que cambia
    pin(WordBlock(build_title([TitleLine("heavy", [say(ANYONE["no"], RED)]),
                               TitleLine("heavy", [yellow(ANYONE["importa"])])],
                              max_width=UPPER_TITLE_WIDTH, heavy_max_size=200), anchor=(UPPER_CENTER_X, SAFE_TOP),
                  end=CUT_IDEA - 0.06, exit_style="blur", behind_subject=True), top=SAFE_TOP, center_x=UPPER_CENTER_X),
    pin(WordBlock(build_title([TitleLine("serif", says(ANYONE, "qué te dediques"))], max_width=LOWER_TITLE_WIDTH,
                              serif_size=96), anchor=(SAFE_CENTER_X, SAFE_TOP), end=ANYONE["ni"].start - 0.08,
                  exit_style="blur"), center_x=SAFE_CENTER_X, bottom=SAFE_BOTTOM),
    pin(WordBlock(build_title([TitleLine("serif", says(ANYONE, "ni si tenés")),
                               TitleLine("serif", [say(ANYONE["conocimientos"])]),
                               TitleLine("heavy", [yellow(ANYONE["técnicos"])])], max_width=LOWER_TITLE_WIDTH,
                              heavy_max_size=190, serif_size=88),
                  anchor=(SAFE_CENTER_X, SAFE_TOP), end=CUT_IDEA - 0.06, exit_style="blur"),
        center_x=SAFE_CENTER_X, bottom=SAFE_BOTTOM),
    # 27 – 33 s: fondo «analizando» con una tarjeta grande
    pin(WordBlock(build_title([TitleLine("serif", says(IDEA, "la idea es que puedas")),
                               TitleLine("heavy", [yellow(IDEA["aplicar"])])], max_width=780, heavy_max_size=190,
                              serif_size=66),
                  anchor=(UPPER_CENTER_X, SAFE_TOP), end=CUT_CLOSING - 0.05, exit_style="blur"),
        top=SAFE_TOP, center_x=UPPER_CENTER_X),
    pin(WordBlock(build_title([TitleLine("serif", says(IDEA, "en tu propia")),
                               TitleLine("heavy", [yellow(IDEA["profesión"])])],
                              max_width=LOWER_TITLE_WIDTH, heavy_max_size=190, serif_size=80),
                  anchor=(SAFE_CENTER_X, SAFE_TOP), end=CUT_CLOSING - 0.05, exit_style="blur"),
        center_x=SAFE_CENTER_X, bottom=SAFE_BOTTOM),
    # 33 – 37 s: cierre
    pin(WordBlock(build_stack([says(CLOSING, "así que"), [say(CLOSING["si"]), yellow(CLOSING["querés"])]], size=100,
                              align="right", tilt_deg=-3, entrances=("from_left", "from_below", "from_right", "from_below")),
                  anchor=(SAFE_RIGHT, SAFE_TOP), end=CLOSING["llevar"].start - 0.04, exit_style="drop"),
        right=SAFE_RIGHT, bottom=SAFE_BOTTOM),
    pin(WordBlock(build_stack([says(CLOSING, "llevar tu"), says(CLOSING, "trabajo al"),
                               [yellow(CLOSING["siguiente"], 1.12)], [yellow(CLOSING["nivel"], 1.12)]], size=130,
                              align="left", tilt_deg=3), anchor=(SAFE_LEFT, SAFE_TOP),
                  end=CLOSING["seguime"].start - 0.20, exit_style="blur"), left=SAFE_LEFT, bottom=SAFE_BOTTOM),
    # «llevar tu trabajo al siguiente nivel»: la barra de experiencia sube un bloque por palabra desde «llevar» y
    # estalla en «LEVEL UP!» en «nivel», arriba de la cabeza
    LevelUpBurst(CLOSING["llevar"].start - 0.06, CLOSING["nivel"].start, CLOSING["seguime"].start - 0.02,
                 center=(560, SAFE_TOP + LEVEL_UP_REACH_ABOVE), pixel_size=7, title_pixel_size=11,
                 step_times=XP_STEP_TIMES),
    # «seguime»: botón «Seguir» con tu usuario; una manito lo toca y pasa a «Siguiendo»
    FollowTap(CLOSING["seguime"].start - 0.02, CLOSING["seguime"].start + 0.48, 60.0,
              center=(SAFE_CENTER_X, SAFE_BOTTOM - FOLLOW_REACH_BELOW), handle="@" + INSTAGRAM_HANDLE,
              hand_height=FOLLOW_HAND_HEIGHT),
]

# Lo que todavía toque una zona de Instagram se corre lo mínimo (y se avisa al armar el plan).
keep_inside(TEXT_BLOCKS)

# Transitions (Guido, 03/12/2026: "y los efectos de transición faltan también"): the cuts between angles get their zoom
# blur on their own (TalkingScene) and the cut to the idea gets a pixelate. No light leaks (30/11/2026, still out).
PIXELATES = [Pixelate(CUT_IDEA)]

# ---------------------------------------------------------------- sonido
# Muchos efectos, sin tapar la voz (Guido, 03/12/2026, «Muchos, sin tapar la voz»): uno en cada corte y en cada
# aparición, como en la v7, pero cada uno medido contra las partes fuertes de la voz (sound.py, SOUND_LEVEL_DB): ninguno
# suena más fuerte que ella. Cada efecto con su pico donde tiene que pegar (peak_sound, M24).
#  · Los «boom» (impact, whoosh): un whoosh sutil en cada corte y un golpe en cada palabra fuerte, medio, y fuerte (tan
#    fuerte como la voz, nunca más) solo en el gancho. Dos «boom» no van a menos de medio segundo: se pisan.
CUT_WHOOSHES = (CUT_HELLO, CUT_CONTENT, ANYONE["ni"].start, CUT_IDEA, CUT_CLOSING, FOLLOW_ANGLE)
KEY_WORD_IMPACTS = (HELLO["potenciar"].start, CONTENT["menos"].start, ANYONE["no"].start, ANYONE["técnicos"].start,
                    IDEA["aplicar"].start, IDEA["profesión"].start)
BOOMS = ([peak_sound(HOOK_IMPACT, "impact", SOUND_LEVEL_STRONG)]
         + [peak_sound(time, "whoosh", SOUND_LEVEL_SUBTLE) for time in CUT_WHOOSHES]
         + [peak_sound(time, "impact", SOUND_LEVEL_MEDIUM) for time in KEY_WORD_IMPACTS])
#  · Los de interfaz o aparición (pop, click, tick, soft_whoosh, chime), sutiles (−12 dB de la voz): cada cambio de
#    ángulo, cada tarjeta o escena que entra, el robotito, el buscador, los toques en el celular, los documentos que
#    caen, el robotito profe y el que corre, el cronómetro, los saltos de experiencia, el «level up» y el «Seguir».
ANGLE_CHANGES = (QUESTION["todo"].start, QUESTION["si"].start, QUESTION["la"].start, MAP_END, CUT_DO_MORE,
                 CONTENT["y", 2].start, CLOSING["llevar"].start)
CARD_AND_SCENE_ENTRANCES = (HELLO["y"].start - 0.06, HELLO["para"].start - 0.20, TOOLS.start - 0.18, TIPS.start - 0.18,
                            EXAMPLES.start - 0.18, CUT_NEW_WAYS - 0.06, FOLDER_ZOOM_START)
INTERFACE_SOUNDS = (
    [peak_sound(time, "soft_whoosh") for time in ANGLE_CHANGES + CARD_AND_SCENE_ENTRANCES]
    + [peak_sound(NEW_WAYS["trabajar"].start + 0.02, "click")]
    + [peak_sound(HELLO["hola"].start + 0.02, "pop"), peak_sound(CLOSING["seguime"].start, "pop"),
       peak_sound(CLOSING["nivel"].start, "chime")]
    + [peak_sound(PROFILE_FLOW.times.typing_start + 0.034 * index, "tick") for index in range(11)]
    + [peak_sound(time, "click") for time in (PROFILE_FLOW.times.result_tap, PROFILE_FLOW.times.reel_tap,
                                              CLOSING["seguime"].start + 0.48)]
    + [peak_sound(time, "soft_whoosh") for time in (PROFILE_FLOW.times.profile_in, PROFILE_FLOW.times.reel_tap + 0.04)]
    + [peak_sound(drop.start, "soft_whoosh") for drop in DOCUMENT_DROPS]
    + [peak_sound(drop.start + 0.34, "pop") for drop in DOCUMENT_DROPS]
    + [peak_sound(TEACH_START, "pop")] + [peak_sound(time, "click") for time in YOUR_WORK_STARTS]
    + [peak_sound(RUN_START, "soft_whoosh")]
    + [peak_sound(RUN_START + 0.13 * step, "tick") for step in range(int((RUN_END - RUN_START) / 0.13))]
    + [peak_sound(STOPWATCH_START, "pop")]
    + [peak_sound(STOPWATCH_START + 0.12 + 0.075 * step, "tick") for step in range(11)]
    + [peak_sound(time, "tick") for time in XP_STEP_TIMES]
)
SOUND_EVENTS = BOOMS + INTERFACE_SOUNDS

# Background music (optional): a royalty-free track under the voice, ducked while you talk (sound.py, BackgroundMusic).
# music_level_db is where its loud parts sit against the loud parts of the voice: -20 by default, -15 at most.
MUSIC_PATH = os.environ.get("KINETIC_EXAMPLE_MUSIC")

PLAN = ReelPlan(video_path=VIDEO_PATH, output_path=OUTPUT_PATH, scenes=SCENES, text_blocks=TEXT_BLOCKS,
                framing_timeline=TIMELINE, eye_tracking_start=EYE_TRACKING_START,
                pixelates=PIXELATES, sound_events=SOUND_EVENTS, music_path=MUSIC_PATH, music_level_db=-20.0)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "cuadros":
        render_stills(PLAN, [float(value) for value in sys.argv[2:]], STILLS_FOLDER)
    else:
        render(PLAN)
