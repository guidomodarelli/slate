"""Plan de «Presentación de la cuenta» con el estilo kinético de la referencia (zache.fs).

Cada corrección se renderiza como una versión nueva (subí VERSION): nunca se pisa la anterior.
  v4: primera versión con el estilo de la referencia al máximo.
  v5: sin palabras separadas con huecos grandes (todas las líneas con el espacio normal entre palabras).

Uso:
  python reel_plan.py                      renderiza reel_v<VERSION>.mp4
  python reel_plan.py cuadros 1.5 8.2 ...  saca cuadros sueltos (png) para revisar el diseño
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.abspath(os.path.join(HERE, "..", "..", "Estilos", "estilo_kinetico"))
sys.path.insert(0, ENGINE)

from constants import RED, WHITE, YELLOW  # noqa: E402
from effects import LightLeak, Pixelate  # noqa: E402
from framing import Framing, FramingTimeline  # noqa: E402
from render import ReelPlan, render, render_stills  # noqa: E402
from scenes import FolderScene, IntroWindowScene, MapCard, MapScene, PhoneScene, TalkingScene  # noqa: E402
from sound import SoundEvent  # noqa: E402
from text_layers import (Recede, TitleLine, WordBlock, WordSpec, build_karaoke, build_stack,  # noqa: E402
                         build_title)
from typography import SERIF  # noqa: E402

VERSION = 5
VIDEO_PATH = os.path.join(HERE, "EXEN6302_corte_v3.mp4")
WORDS_PATH = os.path.join(HERE, "EXEN6302_corte_v3.words.json")
OUTPUT_PATH = os.path.join(HERE, f"reel_v{VERSION}.mp4")
STILLS_FOLDER = os.environ.get("CUADROS_DIR", os.path.join(HERE, f"cuadros_v{VERSION}"))
TRIMMED_PUNCTUATION = ".,;:!¡"
PROPER_NAMES = {"guido": "Guido"}

# Centro de los ojos en el crudo a los 6,6 s (para arrancar el seguimiento).
EYE_TRACKING_START = (6.6, (654, 639))

with open(WORDS_PATH, encoding="utf-8") as words_file:
    WORDS = json.load(words_file)


def start(index):
    return WORDS[index]["start"]


def word(index, color=WHITE, scale=1.0, text=None):
    """Palabra del video, fiel a lo que se dice (en minúscula y sin puntuación final, salvo «?»)."""
    if text is None:
        text = WORDS[index]["word"].strip(TRIMMED_PUNCTUATION).lower()
        text = PROPER_NAMES.get(text, text)
    return WordSpec(text, start(index), color, scale)


def yellow(index, scale=1.0, text=None):
    return word(index, YELLOW, scale, text)


# ---------------------------------------------------------------- cámara: «ángulos» de un mismo plano
TIMELINE = FramingTimeline([
    (0.00, Framing(1.08, 640, 690)),
    (start(2), Framing(1.30, 700, 790, rotation_deg=1.2)),
    (start(10), Framing(1.44, 470, 850, rotation_deg=-1.2)),
    (start(14), Framing(1.20, 600, 760)),
    (start(33), Framing(1.25, 590, 800)),
    (16.95, Framing(1.44, 470, 720, rotation_deg=-1.2)),
    (18.85, Framing(1.12, 620, 560)),
    (start(56), Framing(1.35, 720, 720, rotation_deg=1.2)),
    (23.11, Framing(1.22, 600, 820)),
    (start(67), Framing(1.32, 600, 840)),
    (32.95, Framing(1.44, 470, 720, rotation_deg=-1.2)),
    (start(90), Framing(1.28, 700, 700, rotation_deg=1.2)),
    (36.25, Framing(1.30, 580, 700, push_per_second=0.03)),
])

# ---------------------------------------------------------------- escenas
PHONE_TITLES = [
    WordBlock(build_title([TitleLine("heavy", [yellow(22)]), TitleLine("heavy", [yellow(23)])], max_width=480,
                          heavy_max_size=150, fit_each_heavy_line=True), anchor=(280, 120), end=start(24) - 0.02,
              exit_style="cut"),
    WordBlock(build_title([TitleLine("heavy", [yellow(24), yellow(25), yellow(26)]), TitleLine("heavy", [yellow(27)])],
                          max_width=480, heavy_max_size=150, fit_each_heavy_line=True), anchor=(280, 120),
              end=start(28) - 0.02, exit_style="cut"),
    WordBlock(build_title([TitleLine("heavy", [yellow(28), yellow(29), yellow(30)]), TitleLine("heavy", [yellow(31)]),
                           TitleLine("heavy", [yellow(32)])], max_width=480, heavy_max_size=150, fit_each_heavy_line=True),
              anchor=(280, 110), end=11.10, exit_style="cut"),
]
PHONE_KARAOKE = build_karaoke([yellow(index) if index in (23, 27, 31, 32) else word(index) for index in range(20, 33)],
                              anchor=(280, 1010), size=64, end=11.10)

LEARN_KARAOKE = build_karaoke([word(78), word(79), word(80), yellow(81)], anchor=(300, 690), size=66, end=start(82),
                              style=SERIF, entrance="fade")

SCENES = [
    TalkingScene(0.00, 6.18, TIMELINE),
    IntroWindowScene(6.18, start(20), Framing(1.18, 760, 880), eye_boxes_start=start(17) + 0.05, backdrop_radius=300),
    PhoneScene(start(20), start(33), Framing(1.15, 540, 760), PHONE_TITLES + PHONE_KARAOKE),
    TalkingScene(start(33), 12.91, TIMELINE),
    MapScene(12.91, 16.95, parchment_size=(1300, 3800), seed=3,
             cards=[MapCard((640, 1000), (560, 700), -5, start(40) - 0.12, Framing(1.60, 540, 900), "herramientas", start(40)),
                    MapCard((450, 1880), (560, 700), 4, start(41) - 0.12, Framing(1.35, 560, 860), "consejos", start(41)),
                    MapCard((630, 2760), (560, 700), -3, start(43) - 0.12, Framing(1.15, 560, 820), "ejemplos prácticos",
                            start(43))],
             camera_keys=[(12.91, 110, 40), (start(41) - 0.36, 110, 40), (start(41) - 0.02, 40, 900),
                          (start(43) - 0.36, 40, 900), (start(43) - 0.02, 150, 1780), (16.95, 160, 1840)],
             path_points=[(-60, 380), (640, 1000), (450, 1880), (630, 2760), (1360, 3500)],
             path_reveals=[(12.95, start(40) - 0.10), (start(41) - 0.45, start(41) - 0.10),
                           (start(43) - 0.45, start(43) - 0.10), (start(44), 16.95)]),
    TalkingScene(16.95, 21.58, TIMELINE),
    FolderScene(21.58, 23.11, label_words=[(start(58), "nuevas"), (start(59), "formas"), (start(60), "de"),
                                           (start(61), "trabajar")],
                caption="Trabajo", meta="con IA", click_time=start(61) + 0.02, open_time=start(61) + 0.08,
                zoom_start=22.86, paper_framing=Framing(1.30, 560, 900)),
    TalkingScene(23.11, 27.31, TIMELINE),
    MapScene(27.31, 32.95, parchment_size=(1300, 2600), seed=7,
             cards=[MapCard((690, 1300), (600, 780), -2.5, 27.40, Framing(1.30, 560, 860), inner_blocks=LEARN_KARAOKE)],
             camera_keys=[(27.31, 120, 330), (32.95, 160, 420)],
             path_points=[(-60, 520), (690, 1300), (1380, 2300)],
             path_reveals=[(27.35, 27.80), (32.30, 32.95)]),
    TalkingScene(32.95, 60.0, TIMELINE),
]

# ---------------------------------------------------------------- textos sobre el lienzo
HOOK_LINES = [
    TitleLine("serif", [WordSpec("usá", 0.12), WordSpec("la", 0.18), WordSpec("IA", 0.24), WordSpec("para", 0.30)],
              behind_subject=True),
    TitleLine("heavy", [WordSpec("potenciar", 0.42, YELLOW)], behind_subject=True),
    TitleLine("serif", [WordSpec("tu", 0.60), WordSpec("trabajo", 0.66)]),
]

TEXT_BLOCKS = [
    # 0 – 6 s: gancho arriba («POTENCIAR» detrás de la cabeza, «tu trabajo» adelante) y la pregunta apilada abajo
    WordBlock(build_title(HOOK_LINES, max_width=960, heavy_max_size=190, serif_size=76), anchor=(540, 118), end=6.08,
              exit_style="blur"),
    WordBlock(build_stack([[word(0)], [word(1)]], size=168, align="left", tilt_deg=3, entrances=("from_right", "from_below")),
              anchor=(60, 1080), end=3.30, exit_style="blur", recede=Recede(start(2) - 0.02, (64, 560), 0.46)),
    WordBlock(build_stack([[word(2), word(3), word(4)], [word(5), word(6)], [word(7), word(8), yellow(9, 1.18)]],
                          size=122, align="left", tilt_deg=3), anchor=(60, 1290), end=3.32, exit_style="drop"),
    WordBlock(build_stack([[word(10), word(11)], [word(12), yellow(13, 1.12)]], size=120, align="right", tilt_deg=-3,
                          entrances=("from_left", "from_below", "from_right", "from_below")),
              anchor=(1030, 1440), end=4.70, exit_style="drop"),
    WordBlock(build_stack([[word(14, scale=0.7)], [yellow(15)], [yellow(16)]], size=150, align="center",
                          entrances=("from_below", "from_right", "from_left")), anchor=(540, 1240), end=6.10, exit_style="blur"),
    # 6 – 8 s: presentación en la ventana
    WordBlock(build_stack([[word(17), word(18)], [yellow(19, 1.42)]], size=76, align="left",
                          entrances=("from_left", "from_left", "from_below")), anchor=(64, 770), end=start(20) - 0.02,
              exit_style="cut"),
    # 11 – 13 s: «para potenciar tu trabajo» («POTENCIAR» detrás de la cabeza, «tu trabajo» adelante)
    WordBlock(build_title([TitleLine("serif", [word(33)], behind_subject=True),
                           TitleLine("heavy", [yellow(34)], behind_subject=True),
                           TitleLine("serif", [word(35), word(36)])], max_width=960, heavy_max_size=190, serif_size=76),
              anchor=(540, 150), end=12.86, exit_style="blur"),
    # 13 – 17 s: mapa con tarjetas
    WordBlock(build_title([TitleLine("serif", [word(37), word(38), word(39)])], max_width=700, serif_size=96),
              anchor=(540, 150), end=start(41) - 0.40, exit_style="blur"),
    # 17 – 19 s
    WordBlock(build_stack([[word(45), word(46)], [word(47), word(48)], [word(49)], [yellow(50, 1.2)]], size=112,
                          align="right", tilt_deg=-3, entrances=("from_left", "from_below", "from_right", "from_below")),
              anchor=(1035, 1262), end=18.80, exit_style="drop"),
    # 19 – 21.6 s
    WordBlock(build_title([TitleLine("serif", [word(51), word(52), word(53)]), TitleLine("heavy", [yellow(54)]),
                           TitleLine("heavy", [yellow(55)])], max_width=900, heavy_max_size=200, serif_size=80),
              anchor=(540, 1150), end=20.66, exit_style="blur"),
    WordBlock(build_stack([[word(56)], [yellow(57)]], size=150, align="left", tilt_deg=3,
                          entrances=("from_right", "from_below")), anchor=(60, 1250), end=21.56, exit_style="cut"),
    # 23 – 27 s: «no importa…» detrás de la cabeza, y abajo lo que cambia
    WordBlock(build_title([TitleLine("heavy", [word(62, RED)]), TitleLine("heavy", [yellow(63)])], max_width=900,
                          heavy_max_size=200), anchor=(540, 70), end=27.25, exit_style="blur", behind_subject=True),
    WordBlock(build_title([TitleLine("serif", [word(64), word(65), word(66)])], max_width=860, serif_size=96),
              anchor=(540, 1400), end=25.00, exit_style="blur"),
    WordBlock(build_title([TitleLine("serif", [word(67), word(68), word(69)]), TitleLine("serif", [word(70)]),
                           TitleLine("heavy", [yellow(71)])], max_width=860, heavy_max_size=190, serif_size=88),
              anchor=(540, 1330), end=27.25, exit_style="blur"),
    # 27 – 33 s: mapa con una tarjeta grande
    WordBlock(build_title([TitleLine("serif", [word(72), word(73), word(74), word(75), word(76)]),
                           TitleLine("heavy", [yellow(77)])], max_width=780, heavy_max_size=190, serif_size=66),
              anchor=(540, 110), end=32.90, exit_style="blur"),
    WordBlock(build_title([TitleLine("serif", [word(82), word(83), word(84)]), TitleLine("heavy", [yellow(85)])],
                          max_width=880, heavy_max_size=190, serif_size=80), anchor=(540, 1440), end=32.90, exit_style="blur"),
    # 33 – 37 s: cierre
    WordBlock(build_stack([[word(86), word(87)], [word(88), yellow(89)]], size=100, align="right", tilt_deg=-3,
                          entrances=("from_left", "from_below", "from_right", "from_below")),
              anchor=(1035, 1270), end=start(90) - 0.04, exit_style="drop"),
    WordBlock(build_stack([[word(90), word(91)], [word(92), word(93)], [yellow(94, 1.12)], [yellow(95, 1.12)]], size=130,
                          align="left", tilt_deg=3), anchor=(55, 1150), end=36.20, exit_style="blur"),
    WordBlock(build_stack([[yellow(96)]], size=200, align="center", entrances=("slam",)), anchor=(540, 1180), end=60.0,
              exit_style="cut"),
]

LIGHT_LEAKS = [LightLeak(0.10, 0), LightLeak(6.18, 1), LightLeak(12.91, 0), LightLeak(start(67), 1), LightLeak(27.31, 2),
               LightLeak(32.95, 0), LightLeak(36.25, 1)]
PIXELATES = [Pixelate(27.31)]

SOUND_EVENTS = (
    [SoundEvent(leak.peak_time - 0.13, "whoosh") for leak in LIGHT_LEAKS[1:]]
    + [SoundEvent(time - 0.08, "soft_whoosh") for time in (start(2), start(10), start(14), 16.95, 18.85, start(56), start(90))]
    + [SoundEvent(time, "soft_whoosh") for time in (start(20) - 0.06, start(33) - 0.20, start(40) - 0.18, start(41) - 0.18,
                                                     start(43) - 0.18, 21.52, 22.86)]
    + [SoundEvent(time, "impact") for time in (0.42, start(34), start(54), start(62), start(71), start(77), start(85), start(96))]
    + [SoundEvent(start(61) + 0.02, "click")]
)

PLAN = ReelPlan(video_path=VIDEO_PATH, output_path=OUTPUT_PATH, scenes=SCENES, text_blocks=TEXT_BLOCKS,
                framing_timeline=TIMELINE, eye_tracking_start=EYE_TRACKING_START, light_leaks=LIGHT_LEAKS,
                pixelates=PIXELATES, sound_events=SOUND_EVENTS)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "cuadros":
        render_stills(PLAN, [float(value) for value in sys.argv[2:]], STILLS_FOLDER)
    else:
        render(PLAN)
