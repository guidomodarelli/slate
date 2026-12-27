"""Acabado mate de estudio para copias en memoria de escenas de Medianoche."""

from mathutils import Vector
import bpy


def _softbox(scene, name, position, target, radius, watts, tint):
    source = bpy.data.lights.new(name, "AREA")
    source.shape = "DISK"
    source.size = radius
    source.energy = watts
    source.color = tint
    lamp = bpy.data.objects.new(name, source)
    scene.collection.objects.link(lamp)
    lamp.location = position
    lamp.rotation_euler = (Vector(target) - lamp.location).to_track_quat("-Z", "Y").to_euler()
    lamp.visible_glossy = False


def apply_matte(scene):
    """Eliminar reflejos del set sin borrar degradados, sombras ni los ojos del personaje."""
    for obj in list(scene.objects):
        if obj.type == "LIGHT" or obj.name == "Ciclorama continuo":
            obj.hide_render = True
    for material in bpy.data.materials:
        if not material.node_tree:
            continue
        for shader in material.node_tree.nodes:
            if shader.type != "BSDF_PRINCIPLED":
                continue
            for channel in (
                "Coat Weight",
                "Metallic",
                "Specular IOR Level",
                "Transmission Weight",
                "Sheen Weight",
                "Subsurface Weight",
            ):
                socket = shader.inputs[channel]
                for link in list(socket.links):
                    material.node_tree.links.remove(link)
                socket.default_value = 0
            shader.inputs["Roughness"].default_value = 0.82
            # Reserve emission for intentional luminous details, never the paint or the bezel.
            emission = shader.inputs["Emission Strength"]
            if emission.default_value > 1:
                emission.default_value = 1
    scene.world.color = (0.17, 0.19, 0.24)
    _softbox(scene, "Principal difusa", (-3.9, -4.8, 7.2), (0, 0, 2), 4.5, 820, (1, 0.936, 0.865))
    _softbox(scene, "Relleno frío", (4, -2.5, 3.4), (0, 0, 2), 5.2, 244, (0.70, 0.819, 1))
    _softbox(scene, "Separación suave", (1.9, 2.8, 5.7), (0, 0, 2), 4, 610, (0.78, 0.864, 1))
    scene.render.film_transparent = True
    scene.camera.data.dof.use_dof = False
    scene.render.use_motion_blur = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.08
    scene.cycles.adaptive_min_samples = 3
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.compression = 10
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.19
