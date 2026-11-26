"""Pruebas de la exportación de assets: deja PNG con fondo transparente en las carpetas del catálogo.

Correr con el Python del kit:  python Assets/tests/test_exportar_assets.py
"""
import os
import sys
import tempfile
import traceback

from PIL import Image

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from exportar_assets import EXPORT_GROUPS, export_all  # noqa: E402

EXPECTED_FILES = (
    os.path.join("robotito", "pixel", "robotito_traje_saluda.png"),
    os.path.join("robotito", "pixel", "robotito_profesor_apunta.png"),
    os.path.join("robotito", "pixel", "1x", "robotito_traje_corre_1.png"),
    os.path.join("manitos", "manito_pixel.png"),
    os.path.join("juego", "level_up.png"),
    os.path.join("juego", "barra_xp.png"),
    os.path.join("objetos", "boton_seguir.png"),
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
        name = "robotito_traje_parado.png"
        with Image.open(os.path.join(folder, "robotito", "pixel", name)) as big, \
                Image.open(os.path.join(folder, "robotito", "pixel", "1x", name)) as small:
            assert big.size == (small.width * 10, small.height * 10)
            assert big.resize(small.size, Image.Resampling.NEAREST).tobytes() == small.tobytes()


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
