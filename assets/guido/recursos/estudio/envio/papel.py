"""Plegado radial de una hoja continua con dobleces de ángulo variable, editable sin complementos."""

from math import atan, cos, pi, radians, sin
import bpy

HALF_WIDTH = 1.071
LENGTH = 2.195
KEEL = radians(8.3)
RAYS = (0, KEEL, pi / 8, pi / 4 - KEEL, pi / 4, pi / 4 + KEEL, 3 * pi / 8, pi / 2 - KEEL, pi / 2)


def paint_sheet():
    """La serigrafía queda fijada a la fibra mediante coordenadas de la hoja extendida."""
    sheet = bpy.data.materials["Papel · fibra satinada"].copy()
    sheet.name = "Anverso · tinta de la carta"
    nodes, links = sheet.node_tree.nodes, sheet.node_tree.links
    shader = nodes.get("Principled BSDF")
    uv = nodes.new("ShaderNodeTexCoord").outputs["UV"]
    color = tuple(shader.inputs["Base Color"].default_value)
    masks = []

    def operation(name, first, second=None):
        math = nodes.new("ShaderNodeMath")
        math.operation = name
        for index, incoming in enumerate([first, second]):
            if incoming is None:
                continue
            if isinstance(incoming, (float, int)):
                math.inputs[index].default_value = incoming
            else:
                links.new(incoming, math.inputs[index])
        return math.outputs[0]

    def print_ink(distance, radius, pigment):
        nonlocal color
        mask = operation("LESS_THAN", distance, radius)
        masks.append(mask)
        mix = nodes.new("ShaderNodeMixRGB")
        links.new(mask, mix.inputs[0])
        if isinstance(color, tuple):
            mix.inputs[1].default_value = color
        else:
            links.new(color, mix.inputs[1])
        mix.inputs[2].default_value = bpy.data.materials[pigment].diffuse_color
        color = mix.outputs[0]

    for index, pigment in enumerate(("Laca · bermellón", "Laca · yema", "Esmalte verde agua")):
        distance = nodes.new("ShaderNodeVectorMath")
        distance.operation = "DISTANCE"
        links.new(uv, distance.inputs[0])
        distance.inputs[1].default_value = (-0.57 + 0.26 * index, 0.396, 0)
        print_ink(distance.outputs[1], 0.084, pigment)
    separate = nodes.new("ShaderNodeSeparateXYZ")
    links.new(uv, separate.inputs[0])
    x, y = separate.outputs[:2]
    for index, width in enumerate((1.385, 0.954)):
        dx = operation(
            "MAXIMUM",
            0,
            operation(
                "SUBTRACT", operation("ABSOLUTE", operation("SUBTRACT", x, -0.766 + width / 2)), width / 2
            ),
        )
        dy = operation("SUBTRACT", y, 0.712 + 0.204 * index)
        print_ink(
            operation("ADD", operation("MULTIPLY", dx, dx), operation("MULTIPLY", dy, dy)),
            0.024**2,
            "Esmalte azul noche",
        )
    links.new(color, shader.inputs["Base Color"])
    mask = masks[0]
    for next_mask in masks[1:]:
        mask = operation("MAXIMUM", mask, next_mask)
    relief = nodes.new("ShaderNodeBump")
    relief.inputs["Distance"].default_value = 0.001
    relief.inputs["Strength"].default_value = 0.29
    links.new(mask, relief.inputs["Height"])
    if shader.inputs["Normal"].links:
        links.new(shader.inputs["Normal"].links[0].from_socket, relief.inputs["Normal"])
    links.new(relief.outputs["Normal"], shader.inputs["Normal"])
    shader.inputs["Roughness"].default_value = 0.45
    reverse = bpy.data.materials["Papel · fibra satinada"].copy()
    reverse.name = "Reverso · marfil cálido"
    shader = reverse.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (0.97, 0.81, 0.56, 1)
    shader.inputs["Roughness"].default_value = 0.37
    return sheet, reverse


def build_sheet(collection, parent):
    """Una malla sin cortes. Cada sección gira sobre el pliegue compartido con su vecina."""
    data = bpy.data.armatures.new("Pliegues de la carta")
    rig = bpy.data.objects.new("Bisagras · avión de papel", data)
    collection.objects.link(rig)
    rig.parent = parent
    rig.location.z = LENGTH / 2
    rig.show_in_front = True
    rig.display_type = "WIRE"
    data.display_type = "STICK"
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    vertices = [(0, 0, 0), (0, 0, -LENGTH)]
    faces = []
    groups = {}
    bones = {}
    corner = atan(HALF_WIDTH / LENGTH)
    for side, label in [(-1, "Izquierda"), (1, "Derecha")]:
        previous = None
        last = 1
        for index, (start, stop) in enumerate(zip(RAYS, RAYS[1:])):
            name = f"{label} · {index + 1:02d}"
            bone = data.edit_bones.new(name)
            bone.head = (0, 0, 0)
            bone.tail = (side * sin(start), 0, -cos(start))
            if previous is not None:
                bone.parent = previous
            previous = bone
            bones[side, index] = name
            points = [0, last]
            if start < corner < stop:
                points.append(len(vertices))
                vertices.append((HALF_WIDTH * side, 0, -LENGTH))
            radius = min(HALF_WIDTH / sin(stop), LENGTH / max(0.0001, cos(stop)))
            last = len(vertices)
            points.append(last)
            vertices.append((side * radius * sin(stop), 0, -radius * cos(stop)))
            faces.append(points if side > 0 else points[::-1])
            groups[name] = points[2:]
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.select_set(False)
    groups[bones[1, 0]].extend([0, 1])
    mesh = bpy.data.meshes.new("Una sola hoja de papel")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="Impresión")
    for loop in mesh.loops:
        x, _, z = vertices[loop.vertex_index]
        uv.data[loop.index].uv = (x, -z)
    paper = bpy.data.objects.new("Carta · avión", mesh)
    collection.objects.link(paper)
    paper.parent = rig
    for name, indices in groups.items():
        group = paper.vertex_groups.new(name=name)
        group.add(indices, 1.0, "REPLACE")
    for material in paint_sheet():
        mesh.materials.append(material)
    deform = paper.modifiers.new("Plegado real", "ARMATURE")
    deform.object = rig
    thickness = paper.modifiers.new("Gramaje", "SOLIDIFY")
    thickness.thickness = 0.0065
    thickness.offset = 0.0
    thickness.material_offset = 1
    bevel = paper.modifiers.new("Canto del papel", "BEVEL")
    bevel.width = 0.0028
    bevel.segments = 3
    bevel.use_clamp_overlap = False
    for side in (-1, 1):
        for index in range(8):
            bone = rig.pose.bones[bones[side, index]]
            bone.rotation_mode = "XYZ"
            hinges = ("quilla", "ala", "nariz", "ala", "esquina", "ala", "nariz", "ala")
            signs = (-1, 1, 1, -1, 1, 1, -1, -1)
            action = hinges[index]
            offset = 2 if side < 0 else 0
            control = {
                "esquina": [
                    (1, 0),
                    (18 + offset, 0),
                    (23 + offset, 81),
                    (28 + offset, 178.95),
                    (32 + offset, 178.70),
                ],
                "nariz": [(1, 0), (29 + offset, 0), (34 + offset, 79), (39 + offset, 177.65), (44, 177.39)],
                "quilla": [(1, 0), (37, 0), (42, 28), (48, 79), (55, 77.8), (64, 78.4), (75, 76)],
                "ala": [(1, 0), (43, 0), (48, 44), (53, 77), (58, 69), (63, 74), (69, 71), (75, 66)],
            }[action]
            for frame, angle in control:
                bone.rotation_euler[1] = radians(signs[index] * side * angle)
                bone.keyframe_insert(data_path="rotation_euler", index=1, frame=frame, group=name)
    return rig, paper
