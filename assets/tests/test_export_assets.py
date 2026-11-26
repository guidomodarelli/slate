"""Pruebas de la exportación de assets: deja PNG con fondo transparente en las carpetas del catálogo.

Correr con el Python del kit:  python assets/tests/test_export_assets.py
"""
import os
import sys
import tempfile
import traceback

from PIL import Image

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from export_assets import EXPORT_GROUPS, export_all  # noqa: E402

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


def test_pixel_robot_is_exported_big_and_in_its_original_size():
    with tempfile.TemporaryDirectory() as folder:
        export_all(folder)
        name = "robot_suit_idle.png"
        with Image.open(os.path.join(folder, "robot", "pixel", name)) as big, \
                Image.open(os.path.join(folder, "robot", "pixel", "1x", name)) as small:
            assert big.size == (small.width * 10, small.height * 10)
            assert big.resize(small.size, Image.Resampling.NEAREST).tobytes() == small.tobytes()


def test_file_names_are_in_english_even_though_the_engine_keys_are_in_spanish():
    from export_assets import DRAWN_STYLE_FILE_NAMES, LOOK_FILE_NAMES, OUTFIT_FILE_NAMES
    spanish_keys = set(OUTFIT_FILE_NAMES) | set(DRAWN_STYLE_FILE_NAMES) | (set(LOOK_FILE_NAMES) - {"8bits", "16bits"})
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
