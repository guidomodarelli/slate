"""Open each library independently of its generator and check its assets and surfaces."""

import sys
from runpy import run_path
import bpy
from pathlib import Path
from mathutils import Vector
import json

base = Path(__file__).resolve().parent


def check_modeling():
    """Rebuild the character and props in memory. Loading a preview must never start rendering."""
    if not bpy.app.background:
        raise RuntimeError(
            "Control de modelos · Abrí la biblioteca en un proceso de Blender en segundo plano."
        )
    modeling = base / "modelado"
    sys.path.insert(0, str(modeling))
    from taller import pivot
    from personaje import face
    from gestos import body
    from garaje import coupe
    from marcas import facebook, instagram, whatsapp

    robot = pivot("B3")
    face(pivot("Cabeza", parent=robot), "B3")
    body(robot, "B3")
    assert len(robot.children_recursive) > 20, "El robot quedó incompleto."
    for name, build, variant in (
        ("W1", whatsapp, 1),
        ("I1", instagram, 1),
        ("F1", facebook, 1),
        ("A2", coupe, False),
    ):
        prop = pivot(name)
        build(prop, variant)
        assert prop.children_recursive, name
    objects = set(bpy.context.scene.objects)
    renders = []

    def record_render(scene, *_):
        renders.append(scene.render.filepath)

    bpy.app.handlers.render_init.append(record_render)
    try:
        for module in ("cara-elegida", "figura", "grafito", "mirada", "vuelo", "tipos"):
            run_path(str(modeling / f"{module}.py"))
            assert not renders, (module, "Se inició un render al cargar el módulo", renders)
            assert set(bpy.context.scene.objects) == objects, (module, "Cambió la escena al cargar el módulo")
    finally:
        bpy.app.handlers.render_init.remove(record_render)


check_modeling()
library = Path(sys.argv[-1]).resolve()
summary = {}
manifest = json.loads((library.parent / "catalogo.json").read_text())["assets"]
categories = {
    row.split(":")[0]: row.split(":")[1]
    for row in (library / "blender_assets.cats.txt").read_text().splitlines()
    if ":" in row
}
for file in sorted(library.rglob("*.blend")):
    bpy.ops.wm.open_mainfile(filepath=str(file), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    elements = [collection for collection in bpy.data.collections if collection.asset_data]
    assert len(elements) == 1, file
    collection = elements[0]
    code = collection.name.split(" · ")[0]
    item = manifest[code]
    assert (
        file.name == Path(item["model"]).name
        and collection.preview
        and min(collection.preview.image_size) > 0
    )
    approved = item["status"] == "aprobado"
    assert (
        categories[collection.asset_data.catalog_id]
        == ("Elegidos/" if approved else "Propuestas/") + item["category"]
    )
    tags = {tag.name for tag in collection.asset_data.tags}
    assert ("Elegido" in tags) == approved and ("Propuesta" in tags) != approved, (file, tags)
    assert bool(item.get("approval")) == approved
    from hashlib import sha256

    assert sha256(file.read_bytes()).hexdigest() == item["sha256"]
    assert sha256((library.parent / item["preview"]).read_bytes()).hexdigest() == item["preview_sha256"]
    if code in ("T1", "T3") and approved:
        role = "énfasis" if code == "T1" else "preguntas"
        assert (
            role.capitalize() in tags and role in collection.asset_data.description and role in item["design"]
        )
        assert role == next(obj for obj in collection.all_objects if obj.parent is None)["uso"]
    if code == "B3-cara":
        assert not bpy.data.objects.get("Centro del cuerpo")
        assert {"Cabeza", "Expresión", "Sonrisa", "Ojo derecho", "Ojo izquierdo"}.issubset(
            {obj.name for obj in collection.all_objects}
        )
    objects = list(collection.all_objects)
    visible = [item for item in objects if not item.hide_render and item.type in ("MESH", "CURVE", "FONT")]
    assert visible and scene.camera and len([obj for obj in scene.objects if obj.type == "LIGHT"]) >= 4
    assert not list(bpy.utils.blend_paths(absolute=True, packed=False)), (
        file,
        bpy.utils.blend_paths(absolute=True, packed=False),
    )
    # Each model file can reproduce its preview without external assets.
    for item in visible:
        assert item.data.materials, (file, item.name)
        if item.type == "FONT":
            assert item.data.font.packed_file
    assert len([obj for obj in objects if obj.parent is None]) == 1
    corners = [obj.matrix_world @ Vector(pt) for obj in visible for pt in obj.bound_box]
    span = [max(pt[i] for pt in corners) - min(pt[i] for pt in corners) for i in range(3)]
    assert min(span) > 0.02
    record = {
        "coleccion": collection.name,
        "componentes": len(visible),
        "materiales": len({item.active_material.name for item in visible}),
        "dimensiones": [round(value, 3) for value in span],
    }
    if file.stem == "robot-B3":
        root = next(obj for obj in objects if obj.parent is None)
        assert {"Cabeza", "Expresión", "Centro del cuerpo"}.issubset({obj.name for obj in objects})
        scene.frame_set(1)
        initial = root.rotation_euler.z
        scene.frame_set(26)
        record["giro"] = round(root.rotation_euler.z - initial, 4)
        assert abs(record["giro"]) > 1.5
    summary[file.stem] = record
assert summary and set(summary) == {Path(item["model"]).stem for item in manifest.values()}, len(summary)
(base / "informe-modelos.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
print(
    "Verificados", len(summary), "modelos y", sum(part["componentes"] for part in summary.values()), "piezas"
)
