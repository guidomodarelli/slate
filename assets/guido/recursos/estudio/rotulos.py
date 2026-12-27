"""Títulos de la maqueta. Las letras del perfil están empacadas en las curvas de Blender."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from escena import bpy, camera_at, key, pi, prepare, save, stage


def line(root, label, width, center, color, frame, offset, rotation, end, lean=3):
    """Construye el frente y canto del texto con el diseño tipográfico de la biblioteca."""
    face = next(item for item in root.children_recursive if item.name == "Titular")
    edge = next(item for item in root.children_recursive if item.name == "Canto del titular")
    warm = next(item for item in root.children_recursive if item.name == "Énfasis")
    pivot = bpy.data.objects.new("Renglón · " + label, None)
    root.users_collection[0].objects.link(pivot)
    pivot.parent = root
    for template in (face, edge):
        letters = template.copy()
        letters.data = template.data.copy()
        letters.data.size = 1.0
        letters.data.body = label
        letters.data.bevel_depth = 0.004
        letters.hide_render = False
        letters.data.extrude = 0.064 if template == face else 0.094
        letters.name = ("Frente · " if template == face else "Canto · ") + label
        root.users_collection[0].objects.link(letters)
        letters.parent = pivot
        if color == "white" and template == face:
            letters.data.materials[0] = warm.active_material
        bpy.context.view_layer.update()
        low = min(point[0] for point in letters.bound_box)
        high = max(point[0] for point in letters.bound_box)
        letters.data.size *= width / (high - low)
        bpy.context.view_layer.update()
        low = min(point[1] for point in letters.bound_box)
        high = max(point[1] for point in letters.bound_box)
        letters.location = (0, -0.061 if template == face else 0.099, -(high + low) / 2)
    x, y, z = center
    stage(
        pivot,
        [
            (1, (x + offset, y + 0.317, z + 0.04), rotation, 0.001),
            (max(1, frame - 3), (x + offset, y + 0.317, z + 0.04), rotation, 0.008),
            (frame, (x + 0.14 * offset, y + 0.042, z + 0.057), (8, lean, rotation[2] * 0.34), 0.814),
            (frame + 3, (x - 0.03 * offset, y - 0.088, z - 0.019), (-3, -lean * 0.91, -4), 1.051),
            (frame + 8, (x, y, z), (0, 0, 0), 1.0),
            (end, (x, y - 0.022, z), (0, 0, lean * 0.48), 0.995),
        ],
    )
    if frame <= 4:
        key(pivot, "scale", 1, (0.413,) * 3)
    return pivot


def prepare_letters(code, frames):
    scene, root = prepare(code, frames)
    root.location = (0, 0, 0)
    root.rotation_euler = (0, 0, 0)
    for piece in root.children_recursive:
        piece.hide_render = True
    scene.camera.data.dof.aperture_fstop = 9.0
    return scene, root


def details():
    scene, root = prepare_letters("T1", 52)
    camera_at(
        scene,
        [
            (1, (0.086, 0, 2.91), 6.932, 16, 0.77),
            (9, (0.196, 0, 2.74), 8.214, 5, 0.44),
            (19, (0.205, 0, 2.493), 8.064, -5, 0.23),
            (30, (0.277, 0, 2.232), 8.195, 3, 0.14),
            (52, (0.239, 0, 2.206), 7.935, -2, 0.276),
        ],
    )
    for frame, name, width, level, offset, angle in [
        (4, "MARCA", 2.855, 3.286, -1.031, 33),
        (16, "MODELO", 3.071, 2.26, 1.213, -37),
        (27, "Y AÑO", 2.531, 1.035, -0.553, 24),
    ]:
        field = line(root, name, width, (0, 0, level), "gold", frame, offset, (11, 12, angle), 52)
        front = next(obj for obj in field.children if obj.name.startswith("Frente"))
        color = front.active_material.copy()
        front.data.materials[0] = color
        shader = color.node_tree.nodes.get("Principled BSDF")
        strength = shader.inputs["Emission Strength"]
        for beat, energy in [
            (1, 0.232),
            (frame, 0.625),
            (frame + 5, 0.35),
            (frame + 9, 0.23),
            (frame + 13, 0.134),
            (52, 0.12),
        ]:
            key(strength, "default_value", beat, energy)
        shader.inputs["Base Color"].default_value = (1.0, 0.44, 0.058, 1.0)
        for beat, tint in [
            (1, (1.0, 0.583, 0.063, 1.0)),
            (frame + 6, (1.0, 0.583, 0.063, 1.0)),
            (frame + 14, (1.0, 0.784, 0.395, 1.0)),
        ]:
            key(shader.inputs["Base Color"], "default_value", beat, tint)
    for name, rgb, energy in [
        ("Luz de fondo", (0.115, 0.013, 0.409), 452),
        ("Luz de recorte", (0.523, 0.059, 1.0), 540),
        ("Borde posterior", (1.0, 0.411, 0.068), 449),
    ]:
        lamp = bpy.data.objects[name].data
        lamp.color = rgb
        lamp.energy = energy
    save(scene, "datos")


def friday():
    scene, root = prepare_letters("T3", 47)
    camera_at(
        scene,
        [
            (1, (0.21, 0, 2.464), 7.819, -27, 1.55),
            (12, (0.18, 0, 2.334), 8.512, -9, 0.651),
            (29, (0.211, 0, 2.18), 8.817, 9, 0.262),
            (47, (0.28, 0, 2.164), 8.164, 13, -0.113),
        ],
    )
    line(root, "¿Retirás", 2.743, (-0.057, 0.021, 2.921), "white", 3, -0.432, (50, -16, 39), 47)
    line(root, "un usado", 2.833, (0.015, 0.05, 2.267), "white", 6, 0.728, (-54, 11, -35), 47)
    line(root, "el viernes?", 3.177, (0.011, -0.03, 1.572), "gold", 9, 0.309, (-63, 14, -19), 47)
    for name, rgb, energy in [
        ("Luz de fondo", (0.01, 0.345, 0.452), 383),
        ("Luz de recorte", (0.134, 0.615, 0.913), 384),
        ("Borde posterior", (0.853, 0.135, 0.063), 344),
    ]:
        lamp = bpy.data.objects[name].data
        lamp.color = rgb
        lamp.energy = energy
    # El ejemplo se lee en relieve sobre el mismo papel claro que se va a doblar en la escena siguiente.
    bpy.ops.mesh.primitive_plane_add(size=38, location=(0, 0.519, 2.0), rotation=(pi / 2, 0, 0))
    paper = bpy.context.object
    paper.name = "Papel de la pregunta"
    surface = bpy.data.materials.new("Papel marfil")
    surface.use_nodes = True
    tree = surface.node_tree
    board = tree.nodes.get("Principled BSDF")
    board.inputs["Base Color"].default_value = (0.93, 0.817, 0.65, 1.0)
    board.inputs["Roughness"].default_value = 0.88
    board.inputs["Emission Color"].default_value = (0.98, 0.811, 0.6, 1.0)
    board.inputs["Emission Strength"].default_value = 0.283
    grain = tree.nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 1356
    grain.inputs["Detail"].default_value = 1.6
    bump = tree.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.0035
    bump.inputs["Strength"].default_value = 0.265
    tree.links.new(grain.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], board.inputs["Normal"])
    paper.data.materials.append(surface)
    for part in root.children_recursive:
        if part.type != "FONT" or part.hide_render:
            continue
        ink = part.active_material.copy()
        part.data.materials[0] = ink
        finish = ink.node_tree.nodes.get("Principled BSDF")
        emphasis = part.data.body == "el viernes?"
        front = part.name.startswith("Frente")
        finish.inputs["Base Color"].default_value = (
            ((0.412, 0.0089, 0.016, 1.0) if front else (0.109, 0.002, 0.011, 1.0))
            if emphasis
            else ((0.004, 0.017, 0.061, 1.0) if front else (0.001, 0.003, 0.01, 1.0))
        )
        finish.inputs["Emission Strength"].default_value = 0
        finish.inputs["Metallic"].default_value = 0.296
        finish.inputs["Roughness"].default_value = 0.347
        finish.inputs["Coat Weight"].default_value = 0.11
    bpy.data.objects["Caja de luz · principal"].data.energy = 986
    bpy.data.objects["Franja vertical · reflejo"].data.energy = 172
    bpy.data.objects["Luz de lectura"].data.energy = 128
    # Evitar también la sombra del suelo sobre el papel fuera del encuadre.
    bpy.data.objects["Ciclorama continuo"].hide_render = True
    save(scene, "viernes")


details()
friday()
