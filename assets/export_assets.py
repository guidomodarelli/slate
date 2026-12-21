"""Exporta los assets del estilo de Guido a PNG con fondo transparente, para reusarlos en otros videos o en cualquier
programa de edición (CapCut, Premiere, Canva…).

    python assets/export_assets.py        (con el Python del kit)

Regenera los PNG de assets/ a partir del código del motor (styles/kinetic), así siempre coinciden con lo
que sale en los videos. No toca assets/guido/instagram/ (tus datos reales de Instagram).

Los nombres de archivo van en inglés; las claves del motor siguen en castellano («traje», «saluda»), así que cada una
tiene su nombre en inglés en las tablas de abajo. Un vestuario, pose o versión nueva sin nombre en inglés hace fallar
la exportación con un mensaje claro.
"""
import io
import logging
import os
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

ASSETS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(ASSETS_DIR)
sys.path.insert(0, os.path.join(ROOT, "styles", "kinetic"))
sys.path.insert(0, os.path.join(ROOT, "verification"))

from constants import CANVAS_SIZE  # noqa: E402
from graphics import make_cursor  # noqa: E402
from terminal_report import Reporter  # noqa: E402
from overlays import LevelUpBurst  # noqa: E402
from pixel_assets import make_pixel_hand, make_pixel_star, make_pixel_stopwatch, make_pixel_text  # noqa: E402
from pixel_detail import DETAIL  # noqa: E402
from pixel_props import PROPS, make_prop  # noqa: E402
from pixel_robot import (DEFAULT_LOOK, DEFAULT_OUTFIT, PIXEL_LOOKS, PIXEL_OUTFITS, grid_to_image,  # noqa: E402
                         palette_for, pixel_robot_grid)
from robot import RobotPose  # noqa: E402
from ui_elements import DOCUMENT_STYLES, make_document, make_follow_button  # noqa: E402

PIXEL_EXPORT_SIZE = 4 * DETAIL
ROBOT_EXPORT_SIZE = 10 * DETAIL
HAND_HEIGHT = 240
PIXEL_ROBOT_POSES = {
    "idle": RobotPose(),
    "wave": RobotPose(right_arm_deg=-62, left_arm_deg=112, happy_eyes=True),
    "run_1": RobotPose(left_arm_deg=155, right_arm_deg=115, legs_deg=(129, 51), look=1.0),
    "run_2": RobotPose(left_arm_deg=65, right_arm_deg=25, legs_deg=(51, 129), look=1.0),
    "point": RobotPose(left_arm_deg=-141, right_arm_deg=68, happy_eyes=True),
}
# Claves del motor (en castellano) → nombre en inglés para los archivos
OUTFIT_FILE_NAMES = {"traje": "suit", "profesor": "teacher", "navidad": "christmas", "san_valentin": "valentines",
                     "pascuas": "easter"}
LOOK_FILE_NAMES = {"8bits": "8bit", "16bits": "16bit", "cabezon": "big_head", "negro_amarillo": "black_yellow"}
ROBOT_FOLDER = "robot"
PIXEL_FOLDER = os.path.join(ROBOT_FOLDER, "pixel")
ORIGINAL_SIZE_FOLDER = os.path.join(PIXEL_FOLDER, "1x")
OTHER_VERSIONS_FOLDER = os.path.join(PIXEL_FOLDER, "other_versions")
HANDS_FOLDER = "hands"
GAME_FOLDER = "game"
OBJECTS_FOLDER = "objects"
PROPS_FOLDER = "props"
PNG_SIGNATURE_SIZE = 8
CHUNK_HEADER = struct.Struct(">I4s")
CHUNK_CRC = struct.Struct(">I")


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


def png_content(data):
    """Return the exact non-image chunks and decoded channel bytes of a catalog PNG."""
    with Image.open(io.BytesIO(data), formats=("PNG",)) as image:
        pixels = image.tobytes()
    # The IDAT stream may be compressed differently by two zlib builds. Check
    # every chunk checksum, including IEND, and keep all other bytes in order.
    metadata = []
    position = PNG_SIGNATURE_SIZE
    while position < len(data):
        length, kind = CHUNK_HEADER.unpack_from(data, position)
        checksum = position + CHUNK_HEADER.size + length
        expected = CHUNK_CRC.unpack_from(data, checksum)[0]
        if zlib.crc32(data[position + 4:checksum]) != expected:
            raise ValueError(f"El bloque PNG {kind!r} tiene una suma de comprobación incorrecta.")
        end = checksum + CHUNK_CRC.size
        if kind != b"IDAT":
            metadata.append(data[position:end])
        position = end
    if not metadata or kind != b"IEND":
        raise ValueError("El PNG no tiene un cierre válido.")
    return metadata, pixels


def _save(image, output_dir, relative_path):
    path = Path(output_dir, relative_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = io.BytesIO()
    image.save(encoded, format="PNG")
    data = encoded.getvalue()
    if path.is_file():
        previous = path.read_bytes()
        if data == previous:
            return str(path)
        try:
            stored = png_content(previous)
        except (OSError, ValueError, SyntaxError, struct.error) as error:
            logging.warning("export_assets: se regenera el PNG dañado «%s» (%s).", relative_path, error)
        else:
            if stored == png_content(data):
                return str(path)
    path.write_bytes(data)
    return str(path)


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
            written.append(_save(grid_to_image(grid, palette, ROBOT_EXPORT_SIZE), output_dir, os.path.join(PIXEL_FOLDER, name)))
            written.append(_save(grid_to_image(grid, palette, DETAIL), output_dir, os.path.join(ORIGINAL_SIZE_FOLDER, name)))
    for look_name in PIXEL_LOOKS:
        if look_name == DEFAULT_LOOK:
            continue
        grid = pixel_robot_grid(look_name, RobotPose(), DEFAULT_OUTFIT)
        written.append(_save(grid_to_image(grid, palette_for(look_name), ROBOT_EXPORT_SIZE), output_dir,
                             os.path.join(OTHER_VERSIONS_FOLDER, f"robot_{english_name(LOOK_FILE_NAMES, look_name)}.png")))
    return written


def export_hands(output_dir):
    """La manito pixel que toca (la de los videos)."""
    pixel_hand, _ = make_pixel_hand(HAND_HEIGHT)
    return [_save(pixel_hand, output_dir, os.path.join(HANDS_FOLDER, "hand_pixel.png"))]


def export_game(output_dir):
    """Lo de juego en pixel art: «LEVEL UP!», «+XP», estrellita, cronómetro y la barra de experiencia."""
    written = [_save(make_pixel_text("LEVEL UP!", 12), output_dir, os.path.join(GAME_FOLDER, "level_up.png")),
               _save(make_pixel_text("+XP", PIXEL_EXPORT_SIZE), output_dir, os.path.join(GAME_FOLDER, "plus_xp.png")),
               _save(make_pixel_star(PIXEL_EXPORT_SIZE), output_dir, os.path.join(GAME_FOLDER, "star.png"))]
    stopwatch, _ = make_pixel_stopwatch(45, 120, PIXEL_EXPORT_SIZE)
    written.append(_save(stopwatch, output_dir, os.path.join(GAME_FOLDER, "stopwatch_pixel.png")))
    bar = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))   # la barra se dibuja en el lienzo del reel
    LevelUpBurst(0.0, 10.0, 11.0, (540, 960), step_times=(0.1, 0.2, 0.3)).draw(bar, 1.0)
    written.append(_save(_crop_to_content(bar), output_dir, os.path.join(GAME_FOLDER, "xp_bar.png")))
    return written


def export_objects(output_dir):
    """Lo que imita una interfaz y no va en pixel art: documentos, botón «Seguir» de Instagram y flechita del mouse
    (los usan FolderScene y FollowTap del motor)."""
    written = [_save(make_document(kind, 300), output_dir, os.path.join(OBJECTS_FOLDER, f"document_{kind}.png"))
               for kind in DOCUMENT_STYLES]
    written.append(_save(make_follow_button(560, 140), output_dir, os.path.join(OBJECTS_FOLDER, "follow_button.png")))
    written.append(_save(make_follow_button(560, 140, following=True), output_dir,
                         os.path.join(OBJECTS_FOLDER, "following_button.png")))
    cursor, _ = make_cursor()
    written.append(_save(cursor, output_dir, os.path.join(OBJECTS_FOLDER, "cursor.png")))
    return written


def export_props(output_dir):
    """Los objetos pixel para ilustrar lo que se dice (contrato, balanza, candado, lupa…): pixel_props.PROPS."""
    return [_save(make_prop(name, PIXEL_EXPORT_SIZE), output_dir, os.path.join(PROPS_FOLDER, f"{name}.png"))
            for name in PROPS]


EXPORT_GROUPS = (("Robotito en pixel art", export_pixel_robot), ("Manito pixel", export_hands),
                 ("Cosas de juego (level up, cronómetro)", export_game), ("Objetos e interfaz", export_objects),
                 ("Objetos pixel de lo que se dice", export_props))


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
