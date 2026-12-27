"""Exercise the real studio collection as copied to another computer."""
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
import tempfile
import unittest
import wave

from PIL import ImageFont, Image

LIBRARY = Path(__file__).resolve().parents[1] / "guido" / "recursos"
sys.path.insert(0, str(LIBRARY))


def read_index(relative):
    return json.loads((LIBRARY / relative).read_text(encoding="utf-8"))


def archive_paths(root):
    spec = spec_from_file_location("medianoche_package", LIBRARY / "estudio/empaquetar.py")
    archive = module_from_spec(spec)
    spec.loader.exec_module(archive)
    return set(archive.files_for_archive(root))


class PortableLibraryTests(unittest.TestCase):
    def check_file(self, file, digest):
        with (LIBRARY / file).open("rb") as stream:
            self.assertEqual(file_digest(stream, "sha256").hexdigest(), digest, file)

    def test_packaged_assets_can_be_opened_without_the_editing_project(self):
        files = archive_paths(LIBRARY)
        catalog = read_index("catalogo.json")
        self.assertEqual(catalog["profile"], "guido")
        models = catalog["assets"]
        for code, model in models.items():
            self.assertEqual(model["status"] == "aprobado", bool(model.get("approval")), code)
            for field, digest in (("model", "sha256"), ("preview", "preview_sha256")):
                self.assertIn(Path(model[field]), files)
                self.check_file(model[field], model[digest])
            with Image.open(LIBRARY / model["preview"]) as preview:
                preview.verify()
        for role, name in read_index("fonts.json").items():
            self.assertIn(Path(name), files)
            self.assertGreater(ImageFont.truetype(str(LIBRARY / name), 50).getlength("¿AÑO?"), 0, role)
        self.assertTrue({Path("licencias") / name for name in ("anton.OFL.txt", "archivo.OFL.txt",
                         "bricolagegrotesque.OFL.txt", "fraunces.OFL.txt", "font-awesome.txt")} <= files)
        for scene in read_index("escenas/tomas.json"):
            self.assertTrue(scene["assets"])
            for code in scene["assets"]:
                self.assertEqual(models[code]["status"], "aprobado", scene["id"])
            for field in ("model", "preview", "poster"):
                self.assertIn(Path(scene[field]), files)
            self.check_file(scene["model"], scene["sha256"])

    def test_audio_includes_the_sources_used_by_the_sound_designer(self):
        files = archive_paths(LIBRARY)
        for item in read_index("sonidos/gestos.json").values():
            for cue in [item["pista"], *item["efectos"]]:
                self.assertIn(Path(cue["archivo"]), files)
                self.check_file(cue["archivo"], cue["sha256"])
                with wave.open(str(LIBRARY / cue["archivo"])) as audio:
                    self.assertGreater(audio.getnframes() / audio.getframerate(), cue["pico_s"])
        for path in files:
            if path.suffix == ".wav" and path.name.startswith("music-"):
                self.assertIn(path.with_suffix(".dat"), files)

    def test_private_scratch_and_unrecognized_files_never_ship(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "pruebas").mkdir()
            (root / "pruebas/mezcla.wav").touch()
            (root / "modelos").mkdir()
            (root / "modelos/auto.blend1").touch()
            (root / "modelos/auto.blend").touch()
            self.assertEqual(archive_paths(root), {Path("modelos/auto.blend")})
            (root / "voz.wav").touch()
            with self.assertRaisesRegex(ValueError, "voz.wav"):
                archive_paths(root)

    def test_dry_sounds_cues_and_volume_curve_rebuild_without_a_recording(self):
        from estudio.audio_sources import rebuild

        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / "recursos"
            rebuild(destination)
            expected = {file for file in archive_paths(LIBRARY)
                        if file.suffix == ".wav" and not file.name.startswith("music-")}
            self.assertEqual({file.relative_to(destination) for file in destination.rglob("*.wav")}, expected)
            for relative in expected:
                with (destination / relative).open("rb") as actual, (LIBRARY / relative).open("rb") as reference:
                    self.assertEqual(file_digest(actual, "sha256").digest(), file_digest(reference, "sha256").digest(),
                                     relative)
            cues = json.loads((destination / "sonidos/envio/gestos.json").read_text(encoding="utf-8"))
            self.assertEqual(cues, read_index("sonidos/envio/gestos.json"))
            with self.assertRaises(FileExistsError):
                rebuild(destination)
