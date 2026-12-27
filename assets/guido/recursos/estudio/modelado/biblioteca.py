"""Build the studio setup and model catalog for future edits."""

from taller import ROOT, bpy, pivot as pivot, scene, studio
from personaje import face as face


def product_stage(model, target=1.59, angle=0.47, distance=7.42, lens=60, palette="azul", height=1.18):
    colors = {
        "azul": ("111e32", "4878a2", "4badff", "ffbd81"),
        "carbon": ("171622", "98552e", "f3a140", "ffcb94"),
        "gris": ("141728", "536993", "6a8ee8", "ffbd85"),
        "oscuro": ("0a101e", "343f58", "326bc4", "fafcfd"),
    }[palette]
    camera = studio(colors, model, distance, angle, target + height, target, lens)
    camera.data.dof.aperture_fstop = 5.6
    return camera


def group(model, key, title):
    elements = bpy.data.collections.new(title)
    stage = bpy.data.collections.new("Estudio · iluminación y cámara")
    scene.collection.children.link(elements)
    scene.collection.children.link(stage)
    members = {model, *model.children_recursive}
    for element in list(scene.objects):
        collection = elements if element in members else stage
        for current in list(element.users_collection):
            current.objects.unlink(element)
        collection.objects.link(element)
    elements.asset_mark()
    elements.asset_data.description = "Guido · " + title + " · propuesta para revisión"
    for tag in ("Guido", "Propuesta", key):
        elements.asset_data.tags.new(tag)
    model["identificador"] = key
    model["estado"] = "propuesta"
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.region_3d.view_perspective = "CAMERA"
                space.overlay.show_overlays = False
                space.shading.color_type = "MATERIAL"
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = model
    return elements


def expose(model, key, title, folder, width=480, height=480, samples=16, save=True):
    output = ROOT / folder / (key + ".png")
    scene.cycles.samples = samples
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.image_settings.color_mode = "RGBA"
    if save:
        group(model, key, title)
        scene.render.filepath = "//../vistas/pruebas/" + key + "/"
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "modelos" / (key + ".blend")), compress=True)
    scene.render.filepath = str(output)
    bpy.ops.render.render(write_still=True)
