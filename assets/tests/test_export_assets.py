"""Pruebas de la exportación de assets: deja PNG con fondo transparente en las carpetas del catálogo.

Correr con el Python del kit:  python assets/tests/test_export_assets.py
"""
import os
import sys
import tempfile
import traceback

from PIL import Image

ASSETS_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ASSETS_FOLDER)

from export_assets import EXPORT_GROUPS, PIXEL_ROBOT_POSES, export_all  # noqa: E402
import pixel_robot  # noqa: E402  (export_assets ya dejó importable styles/kinetic)

# Lo que no sale del exportador: los datos reales de Instagram de Guido
NOT_EXPORTED_FOLDERS = (os.path.join("guido", "instagram"),)
DATE_OUTFITS = ("navidad", "san_valentin", "pascuas")

# Sin esto, con la salida por un pipe (cp1252 en Windows, como la lee Claude) el ✔ rompe la suite aunque las
# pruebas pasen: el error del ✔ cae en el except y el ✘ termina el programa con UnicodeEncodeError.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

EXPECTED_FILES = (
    os.path.join("robot", "pixel", "robot_suit_wave.png"),
    os.path.join("robot", "pixel", "robot_teacher_point.png"),
    os.path.join("robot", "pixel", "1x", "robot_suit_run_1.png"),
    os.path.join("hands", "hand_pixel.png"),
    os.path.join("game", "level_up.png"),
    os.path.join("game", "xp_bar.png"),
    os.path.join("objects", "follow_button.png"),
    os.path.join("props", "contract.png"),
    os.path.join("props", "kitchen.png"),
)


def test_export_writes_every_group_as_transparent_pngs():
    with tempfile.TemporaryDirectory() as folder:
        groups = export_all(folder)
        assert set(groups) == {name for name, _ in EXPORT_GROUPS}
        written = [path for paths in groups.values() for path in paths]
        assert len(written) == len(set(written)) and all(os.path.isfile(path) for path in written)
        for relative in EXPECTED_FILES:
            assert os.path.join(folder, relative) in written
        for path in written:
            with Image.open(path) as image:
                assert image.mode == "RGBA"
                alpha = image.getchannel("A")
                assert alpha.getextrema()[1] == 255, f"{path} quedó vacío"
                assert min(alpha.getpixel((0, 0)), alpha.getpixel((image.width - 1, 0))) < 255, f"{path} sin fondo transparente"


def _versioned_pngs():
    """Los PNG que están en assets/ (sin los datos de Instagram), como rutas relativas."""
    found = set()
    for folder, _, files in os.walk(ASSETS_FOLDER):
        relative_folder = os.path.relpath(folder, ASSETS_FOLDER)
        if any(relative_folder.startswith(excluded) for excluded in NOT_EXPORTED_FOLDERS):
            continue
        found |= {os.path.normpath(os.path.join(relative_folder, name)) for name in files if name.endswith(".png")}
    return found


def test_the_exporter_writes_exactly_the_versioned_pngs_byte_by_byte():
    # Si un dibujo cambia sin regenerar, o queda un PNG que ya no sale del motor (un asset viejo), falla.
    with tempfile.TemporaryDirectory() as folder:
        written = {os.path.relpath(path, folder): path for paths in export_all(folder).values() for path in paths}
        versioned = _versioned_pngs()
        assert set(written) == versioned, (f"sobran en assets/: {sorted(versioned - set(written))}; "
                                           f"faltan: {sorted(set(written) - versioned)}")
        different = []
        for relative, path in written.items():
            with open(path, "rb") as exported, open(os.path.join(ASSETS_FOLDER, relative), "rb") as kept:
                if exported.read() != kept.read():
                    different.append(relative)
    assert not different, f"distintos de lo que exporta el motor (corré python assets/export_assets.py): {different}"


def _colors_in(grid, box=None):
    if box:
        x0, y0, x1, y1 = box
        grid = grid[max(0, y0):y1 + 1, max(0, x0):x1 + 1]
    return set(int(color) for color in set(grid.flatten().tolist()))


def test_each_date_outfit_is_recognizable_in_every_pose():
    look = pixel_robot.PIXEL_LOOKS[pixel_robot.DEFAULT_LOOK]
    head_x0, head_y0, head_x1, _ = look.head
    above_head = (0, 0, look.canvas[0] - 1, head_y0 - 1)
    visor_left, visor_top, visor_right, visor_bottom = look.visor_inset
    visor = (head_x0 + visor_left, head_y0 + visor_top, head_x1 - visor_right, look.head[3] - visor_bottom)
    left_of_body = (0, look.body[1], look.body[0] - 1, look.canvas[1] - 1)
    for pose_name, pose in PIXEL_ROBOT_POSES.items():
        suit = pixel_robot.pixel_robot_grid(pixel_robot.DEFAULT_LOOK, pose, "traje")
        grids = {outfit: pixel_robot.pixel_robot_grid(pixel_robot.DEFAULT_LOOK, pose, outfit) for outfit in DATE_OUTFITS}
        for outfit, grid in grids.items():
            assert grid.shape == suit.shape, f"{outfit} {pose_name}: otro tamaño de lienzo"
            assert pixel_robot.SUIT in _colors_in(grid), f"{outfit} {pose_name}: perdió el traje (es su marca)"
        christmas, valentines, easter = (grids[outfit] for outfit in DATE_OUTFITS)
        assert {pixel_robot.SANTA_RED, pixel_robot.FUR} <= _colors_in(christmas, above_head), pose_name
        assert pixel_robot.SCARF in _colors_in(christmas) and pixel_robot.HAIR not in _colors_in(christmas), pose_name
        assert pixel_robot.HEART in _colors_in(valentines, visor), f"{pose_name}: sin ojos de corazón"
        assert pixel_robot.EYE not in _colors_in(valentines), f"{pose_name}: quedaron los ojos amarillos"
        assert pixel_robot.HEART in _colors_in(valentines, above_head), f"{pose_name}: sin corazones flotando"
        assert pixel_robot.BUNNY_PINK in _colors_in(easter, above_head), f"{pose_name}: sin orejas de conejo"
        assert pixel_robot.EGG in _colors_in(easter, left_of_body), f"{pose_name}: sin el huevo de Pascua"


def test_pixel_robot_is_exported_big_and_in_its_original_size():
    with tempfile.TemporaryDirectory() as folder:
        export_all(folder)
        name = "robot_suit_idle.png"
        with Image.open(os.path.join(folder, "robot", "pixel", name)) as big, \
                Image.open(os.path.join(folder, "robot", "pixel", "1x", name)) as small:
            assert big.size == (small.width * 10, small.height * 10)
            assert big.resize(small.size, Image.Resampling.NEAREST).tobytes() == small.tobytes()


def test_file_names_are_in_english_even_though_the_engine_keys_are_in_spanish():
    from export_assets import LOOK_FILE_NAMES, OUTFIT_FILE_NAMES
    spanish_keys = set(OUTFIT_FILE_NAMES) | (set(LOOK_FILE_NAMES) - {"8bits", "16bits"})
    spanish_words = spanish_keys | {"robotito", "manito", "saluda", "apunta", "corre", "parado", "juego", "objetos",
                                    "boton", "documento", "cronometro", "dibujado", "otras_versiones"}
    with tempfile.TemporaryDirectory() as folder:
        written = [os.path.relpath(path, folder) for paths in export_all(folder).values() for path in paths]
    leftovers = [path for path in written if any(word in path for word in spanish_words)]
    assert not leftovers, f"nombres en castellano: {leftovers}"
    assert all(path == path.lower() for path in written), "los nombres van en minúsculas"


def test_a_new_engine_key_without_an_english_name_stops_the_export_with_a_clear_message():
    from export_assets import OUTFIT_FILE_NAMES, english_name
    assert english_name(OUTFIT_FILE_NAMES, "traje") == "suit"
    try:
        english_name(OUTFIT_FILE_NAMES, "astronauta")
    except ValueError as error:
        assert "falta el nombre en inglés de «astronauta»" in str(error)
    else:
        raise AssertionError("una clave sin nombre en inglés tiene que dar error")


def test_the_instagram_profile_points_to_its_photo_with_the_new_name():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                    "styles", "kinetic"))
    from ui_elements import load_instagram_profile
    profile_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "guido", "instagram",
                                "profile.json")
    profile = load_instagram_profile(profile_path)
    assert profile.photo_path and os.path.isfile(profile.photo_path), profile.photo_path


def run_all():
    tests = [(name, function) for name, function in sorted(globals().items()) if name.startswith("test_") and callable(function)]
    failures = 0
    for name, function in tests:
        try:
            function()
            print(f"  ✔ {name}")
        except Exception:
            failures += 1
            print(f"  ✘ {name}\n{traceback.format_exc()}")
    print(f"{len(tests) - failures}/{len(tests)} pruebas pasaron")
    return failures


if __name__ == "__main__":
    sys.exit(1 if run_all() else 0)
