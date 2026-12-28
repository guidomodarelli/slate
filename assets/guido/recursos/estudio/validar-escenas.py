"""Check that the animated library works in isolation, without rendering or modifying a master."""

import hashlib
import json
from pathlib import Path
import bpy
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contactos import inspect_motion
from precision import VARIANTS

root = Path(__file__).resolve().parents[1]
catalog = json.loads((root / "catalogo.json").read_text())["assets"]
takes = json.loads((root / "escenas/tomas.json").read_text())
assert takes and len({take["id"] for take in takes}) == len(takes)
indexed = {take["id"]: take for take in takes}
verified = set()


def appended_takes(take):
    """Accept only declared material whose source and actors are part of the current library."""
    references = set()
    for name in take.get("source_takes", ()):
        original = indexed[name]
        assert name != take["id"] and set(original["assets"]) <= set(take["assets"]), (take["id"], name)
        source = (root / original["model"]).resolve()
        assert source.is_relative_to(root / "escenas") and source.suffix == ".blend", source
        assert hashlib.sha256(source.read_bytes()).hexdigest() == original["sha256"], source
        references.add(source)
    return references


def inspect(file, frames=None, *, archive=False, appended=()):
    assert file.resolve().is_relative_to(root) and file.is_file(), file
    verified.add(file)
    bpy.ops.wm.open_mainfile(filepath=str(file), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    assert not bpy.data.libraries, (file, "Bibliotecas sin resolver")
    # An appended collection retains its optional source in Blender's weak references.
    # No linked datablocks are allowed. Every such path must stay inside the same model library.
    approved = {(root / entry["model"]).resolve() for entry in catalog.values() if entry["status"] == "aprobado"}
    approved.update(appended)
    for name in bpy.utils.blend_paths(absolute=False, packed=False):
        local = Path(bpy.path.abspath(name)).resolve()
        assert name.startswith("//") and local.is_file() and local.is_relative_to(root.parent), (file, name)
        assert archive or local in approved, (file, name)
    assert scene.camera and scene.camera.type == "CAMERA", file
    assert scene.render.filepath.startswith("//"), (file, scene.render.filepath)
    if frames:
        assert scene.frame_end - scene.frame_start + 1 == frames, (file, scene.frame_end, frames)
        assert scene.render.fps / scene.render.fps_base == 25
    poses = set()
    for frame in (scene.frame_start, (scene.frame_start + scene.frame_end) // 2, scene.frame_end):
        scene.frame_set(frame)
        # A drawn connection animates its curve's bevel while both endpoints keep their transforms.
        transforms = tuple(
            (obj.hide_render, tuple(round(value, 4) for row in obj.matrix_world for value in row))
            for obj in scene.objects
        )
        profiles = tuple(
            (obj.data.bevel_factor_start, obj.data.bevel_factor_end)
            for obj in scene.objects
            if obj.type == "CURVE"
        )
        poses.add((transforms, profiles))
    if not archive:
        assert len(poses) >= 2, (file, "Sin cambios de pose")
    assert all(font.filepath == "<builtin>" or font.packed_file for font in bpy.data.fonts)
    print("Verificada", file.name, scene.frame_end, len(scene.objects), len(poses), flush=True)


for take in takes:
    file = root / take["model"]
    for field in ["preview", "poster"]:
        assert (root / take[field]).stat().st_size > 500
    assert hashlib.sha256(file.read_bytes()).hexdigest() == take["sha256"], file
    assert all(catalog[code]["status"] == "aprobado" for code in take["assets"])
    inspect(file, take.get("source_frames", take["frames"]), appended=appended_takes(take))
    base, _ = VARIANTS.get(take["id"], (take["id"], None))
    inspect_motion(bpy.context.scene, base)
    for field, digest in [("original", "original_sha256"), ("variant_source", "variant_sha256")]:
        if field in take:
            source = root / take[field]
            assert hashlib.sha256(source.read_bytes()).hexdigest() == take[digest], source
            if source not in verified:
                inspect(source)
inspect(root / "escenas/envio/toma-original.blend")
archive = root / "escenas/archivo"
for row in json.loads((archive / "indice.json").read_text()):
    file = archive / row["archivo"]
    assert hashlib.sha256(file.read_bytes()).hexdigest() == row["sha256"], file
    inspect(file, archive=True)
    assert bpy.context.scene.frame_end == row["cuadros"], file
    assert {
        Path(bpy.path.abspath(name)).resolve() for name in bpy.utils.blend_paths(absolute=False, packed=False)
    } == {(archive / texture).resolve() for texture in row["texturas"]}, file
inventory = {path for path in (root / "escenas").rglob("*.blend") if "pruebas" not in path.parts}
assert inventory == verified, inventory ^ verified
print(f"Verificadas {len(takes)} escenas y sus {len(verified)} fuentes de Blender.", flush=True)
