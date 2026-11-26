"""Exporta los assets del estilo de Guido a PNG con fondo transparente, para reusarlos en otros videos o en cualquier
programa de edición (CapCut, Premiere, Canva…).

    python assets/export_assets.py        (con el Python del kit)

Regenera los PNG de assets/ a partir del código del motor (styles/kinetic), así siempre coinciden con lo
que sale en los videos. No toca assets/guido/instagram/ (tus datos reales de Instagram).

Los nombres de archivo van en inglés; las claves del motor siguen en castellano («traje», «saluda»), así que cada una
tiene su nombre en inglés en las tablas de abajo. Un vestuario, pose o versión nueva sin nombre en inglés hace fallar
la exportación con un mensaje claro.
"""
import os
import sys
from dataclasses import dataclass

from PIL import Image

ASSETS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(ASSETS_DIR)
sys.path.insert(0, os.path.join(ROOT, "styles", "kinetic"))
sys.path.insert(0, os.path.join(ROOT, "verification"))

from graphics import make_cursor  # noqa: E402
from terminal_report import Reporter  # noqa: E402
from overlays import LevelUpBurst  # noqa: E402
from pixel_assets import make_pixel_hand, make_pixel_star, make_pixel_stopwatch, make_pixel_text  # noqa: E402
from pixel_robot import (DEFAULT_LOOK, PIXEL_LOOKS, PIXEL_OUTFITS, grid_to_image, palette_for,  # noqa: E402
                         pixel_robot_grid)
from robot import ROBOT_STYLES, RobotPose, render_robot  # noqa: E402
from ui_elements import (DOCUMENT_STYLES, draw_stopwatch_hand, make_document, make_follow_button,  # noqa: E402
                         make_hand_pointer, make_hand_pointing_at_viewer, make_stopwatch)

PIXEL_EXPORT_SIZE = 10
DRAWN_ROBOT_HEIGHT = 600
HAND_HEIGHT = 240
CANVAS_FOR_EFFECTS = (1080, 1920)
PIXEL_ROBOT_POSES = {
    "idle": RobotPose(),
    "wave": RobotPose(right_arm_deg=-62, left_arm_deg=112, happy_eyes=True),
    "run_1": RobotPose(left_arm_deg=155, right_arm_deg=115, legs_deg=(129, 51), look=1.0),
    "run_2": RobotPose(left_arm_deg=65, right_arm_deg=25, legs_deg=(51, 129), look=1.0),
    "point": RobotPose(left_arm_deg=-141, right_arm_deg=68, happy_eyes=True),
}
WAVING_POSE = "wave"
# Claves del motor (en castellano) → nombre en inglés para los archivos
OUTFIT_FILE_NAMES = {"traje": "suit", "profesor": "teacher", "navidad": "christmas", "san_valentin": "valentines",
                     "pascuas": "easter"}
LOOK_FILE_NAMES = {"8bits": "8bit", "16bits": "16bit", "cabezon": "big_head", "negro_amarillo": "black_yellow"}
DRAWN_STYLE_FILE_NAMES = {"clasico": "classic", "navidad": "christmas", "san_valentin": "valentines", "pascuas": "easter",
                          "profesor": "teacher"}
DEFAULT_OUTFIT = "traje"
DEFAULT_DRAWN_STYLE = "clasico"
ROBOT_FOLDER = "robot"
PIXEL_FOLDER = os.path.join(ROBOT_FOLDER, "pixel")
ORIGINAL_SIZE_FOLDER = os.path.join(PIXEL_FOLDER, "1x")
OTHER_VERSIONS_FOLDER = os.path.join(PIXEL_FOLDER, "other_versions")
DRAWN_FOLDER = os.path.join(ROBOT_FOLDER, "drawn")
HANDS_FOLDER = "hands"
GAME_FOLDER = "game"
OBJECTS_FOLDER = "objects"


@dataclass
class ExportedGroup:
    """Lo que se exportó de un grupo (con la forma que espera Reporter.results)."""
    name: str
    status: str
    detail: str


class ExportReporter(Reporter):
    """El reporte del verificador, con un cierre propio para la exportación."""

    def done(self, message):
        line = "═" * (len(message) + 4)
        self._write("\n" + self._paint(f"╔{line}╗\n║  {message}  ║\n╚{line}╝\n", "ok"))


def _save(image, output_dir, relative_path):
    path = os.path.join(output_dir, relative_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    image.save(path)
    return path


def english_name(table, key):
    """El nombre en inglés de una clave del motor. ValueError si falta (así nadie inventa un nombre al pasar)."""
    try:
        return table[key]
    except KeyError as error:
        raise ValueError(f"export_assets.english_name: falta el nombre en inglés de «{key}» "
                         f"(sumalo a la tabla que tiene {', '.join(sorted(table))})") from error


def _crop_to_content(image):
    box = image.getchannel("A").getbbox()
    return image.crop(box) if box else image


def export_pixel_robot(output_dir):
    """El robotito elegido (16 bits) en cada pose y vestuario, grande y en tamaño original (1x), y las otras
    versiones que se probaron."""
    written = []
    palette = palette_for(DEFAULT_LOOK)
    for outfit in PIXEL_OUTFITS:
        for pose_name, pose in PIXEL_ROBOT_POSES.items():
            grid = pixel_robot_grid(DEFAULT_LOOK, pose, outfit)
            name = f"robot_{english_name(OUTFIT_FILE_NAMES, outfit)}_{pose_name}.png"
            written.append(_save(grid_to_image(grid, palette, PIXEL_EXPORT_SIZE), output_dir, os.path.join(PIXEL_FOLDER, name)))
            written.append(_save(grid_to_image(grid, palette, 1), output_dir, os.path.join(ORIGINAL_SIZE_FOLDER, name)))
    for look_name in PIXEL_LOOKS:
        if look_name == DEFAULT_LOOK:
            continue
        grid = pixel_robot_grid(look_name, RobotPose(), DEFAULT_OUTFIT)
        written.append(_save(grid_to_image(grid, palette_for(look_name), PIXEL_EXPORT_SIZE), output_dir,
                             os.path.join(OTHER_VERSIONS_FOLDER, f"robot_{english_name(LOOK_FILE_NAMES, look_name)}.png")))
    return written


def export_drawn_robot(output_dir):
    """La versión dibujada anterior del robotito, con sus disfraces."""
    written = []
    for style in ROBOT_STYLES:
        written.append(_save(render_robot(RobotPose(), DRAWN_ROBOT_HEIGHT, style), output_dir,
                             os.path.join(DRAWN_FOLDER, f"robot_{english_name(DRAWN_STYLE_FILE_NAMES, style)}.png")))
    classic = english_name(DRAWN_STYLE_FILE_NAMES, DEFAULT_DRAWN_STYLE)
    written.append(_save(render_robot(PIXEL_ROBOT_POSES[WAVING_POSE], DRAWN_ROBOT_HEIGHT, DEFAULT_DRAWN_STYLE), output_dir,
                         os.path.join(DRAWN_FOLDER, f"robot_{classic}_{WAVING_POSE}.png")))
    return written


def export_hands(output_dir):
    pixel_hand, _ = make_pixel_hand(HAND_HEIGHT)
    drawn_hand, _ = make_hand_pointer(HAND_HEIGHT)
    pointing_hand, _ = make_hand_pointing_at_viewer(HAND_HEIGHT)
    return [_save(pixel_hand, output_dir, os.path.join(HANDS_FOLDER, "hand_pixel.png")),
            _save(drawn_hand, output_dir, os.path.join(HANDS_FOLDER, "hand.png")),
            _save(pointing_hand, output_dir, os.path.join(HANDS_FOLDER, "hand_pointing_at_you.png"))]


def export_game(output_dir):
    """Lo de juego en pixel art: «LEVEL UP!», «+XP», estrellita, cronómetro y la barra de experiencia."""
    written = [_save(make_pixel_text("LEVEL UP!", 12), output_dir, os.path.join(GAME_FOLDER, "level_up.png")),
               _save(make_pixel_text("+XP", 10), output_dir, os.path.join(GAME_FOLDER, "plus_xp.png")),
               _save(make_pixel_star(10), output_dir, os.path.join(GAME_FOLDER, "star.png"))]
    stopwatch, _ = make_pixel_stopwatch(45, 120, PIXEL_EXPORT_SIZE)
    written.append(_save(stopwatch, output_dir, os.path.join(GAME_FOLDER, "stopwatch_pixel.png")))
    bar = Image.new("RGBA", CANVAS_FOR_EFFECTS, (0, 0, 0, 0))
    LevelUpBurst(0.0, 10.0, 11.0, (540, 960), step_times=(0.1, 0.2, 0.3)).draw(bar, 1.0)
    written.append(_save(_crop_to_content(bar), output_dir, os.path.join(GAME_FOLDER, "xp_bar.png")))
    return written


def export_objects(output_dir):
    """Documentos, botón «Seguir», cronómetro dibujado y flechita del mouse."""
    written = [_save(make_document(kind, 300), output_dir, os.path.join(OBJECTS_FOLDER, f"document_{kind}.png"))
               for kind in DOCUMENT_STYLES]
    written.append(_save(make_follow_button(560, 140), output_dir, os.path.join(OBJECTS_FOLDER, "follow_button.png")))
    written.append(_save(make_follow_button(560, 140, following=True), output_dir,
                         os.path.join(OBJECTS_FOLDER, "following_button.png")))
    stopwatch, center, face = make_stopwatch(320)
    stopwatch = stopwatch.copy()
    draw_stopwatch_hand(stopwatch, center, face, 60, 140)
    written.append(_save(stopwatch, output_dir, os.path.join(OBJECTS_FOLDER, "stopwatch.png")))
    cursor, _ = make_cursor()
    written.append(_save(cursor, output_dir, os.path.join(OBJECTS_FOLDER, "cursor.png")))
    return written


EXPORT_GROUPS = (("Robotito en pixel art", export_pixel_robot), ("Robotito dibujado (versión anterior)", export_drawn_robot),
                 ("Manitos", export_hands), ("Cosas de juego (level up, cronómetro)", export_game),
                 ("Objetos e interfaz", export_objects))


def export_all(output_dir=ASSETS_DIR):
    """Exporta todo y devuelve {nombre del grupo: [rutas escritas]}."""
    return {name: export(output_dir) for name, export in EXPORT_GROUPS}


def use_utf8_output():
    """En Windows, la salida por un pipe (como la lee Claude) es cp1252 y el recuadro del reporte rompe el programa
    antes de exportar nada: se pasa a UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main():
    use_utf8_output()
    reporter = ExportReporter(total_steps=len(EXPORT_GROUPS))
    reporter.banner("Assets de Guido → PNG")
    groups = []
    try:
        for name, export in EXPORT_GROUPS:
            reporter.step(name)
            written = export(ASSETS_DIR)
            groups.append(ExportedGroup(name, "ok", f"{len(written)} archivo(s)"))
        reporter.stop()
    except (OSError, ValueError, RuntimeError) as error:
        reporter.fatal(f"export_assets: falló «{name}»: {error}")
        return 1
    reporter.results(groups)
    total = sum(int(group.detail.split()[0]) for group in groups)
    reporter.done(f"{total} PNG listos en {os.path.relpath(ASSETS_DIR, ROOT)}/ (catálogo: assets/README.md)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
