"""Conservar exactamente la cabeza elegida en la prueba de Grafito. El traje nuevo se decide por separado."""

import sys
from pathlib import Path


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from biblioteca import bpy, face, group, pivot, ROOT, scene, studio

    name = "Medianoche · cabeza B3"
    head = pivot("Cabeza", (0, 0, 2.22), rotation=(0.04, 0.073, 0.04))
    face(head, "B3")
    studio(("171622", "d2884c", "fc8b42", "ffdfa9"), head, 8.58, 0.51, 3.43, 2.29, 57)
    group(head, "B3-cara", name)
    asset = bpy.data.collections[name]
    head["estado"] = "Cara B3 elegida el 27/12/2026. Cuerpo por separado."
    asset.asset_data.description = (
        "Medianoche B3 · cabeza elegida por Guido, con ojos, cejas y sonrisa independientes."
    )
    asset.asset_data.tags.remove(asset.asset_data.tags["Propuesta"])
    for tag in ("Elegido", "Robot", "B3"):
        asset.asset_data.tags.new(tag)
    scene.render.fps = 25
    scene.render.resolution_x = 610
    scene.render.resolution_y = 744
    scene.cycles.samples = 18
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = "//../vistas/primer-plano-B3-"
    with bpy.context.temp_override(id=asset):
        result = bpy.ops.ed.lib_id_load_custom_preview(
            filepath=str(Path(__file__).resolve().parents[2] / "vistas/archivo/detalle-B3.png")
        )
        assert "FINISHED" in result
    library = ROOT
    target = library / "modelos/robot-B3-cara.blend"
    assert not target.exists()
    bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(target), load_ui=False, use_scripts=False)
    asset = bpy.data.collections[name]
    assert asset.asset_data and asset.preview and min(asset.preview.image_size) > 0
    assert not list(bpy.utils.blend_paths(absolute=True, packed=False))
    assert not bpy.data.objects.get("Centro del cuerpo")
    assert all(
        bpy.data.objects.get(key) for key in ("Cabeza", "Expresión", "Ojo derecho", "Ojo izquierdo", "Sonrisa")
    )
    print(name, len(asset.all_objects), "elementos. Vista integrada", tuple(asset.preview.image_size))
