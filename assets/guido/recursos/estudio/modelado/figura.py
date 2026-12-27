"""Cuatro opciones de Grafito, en estudio. La cámara, las luces y los modelos se pueden editar."""

import sys
from pathlib import Path


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from taller import bpy, draw, pi, pivot, scene, studio
    from personaje import face
    from gestos import body

    mode, kind = sys.argv[-2:]
    names = {"B": "Grafito", "B1": "Ónix", "B2": "Titanio", "B3": "Medianoche"}
    identity = names[kind]
    hero = pivot(identity)
    torax = pivot("Centro del cuerpo", parent=hero)
    head = pivot(
        "Cabeza",
        (0, 0, {"B": 3.356, "B1": 3.38, "B2": 3.344, "B3": 3.457}[kind]),
        torax,
        {
            "B": (0.023, 0.074, 0.039),
            "B1": (-0.005, -0.093, 0.095),
            "B2": (-0.036, 0.033, -0.045),
            "B3": (0.025, 0.112, 0.071),
        }[kind],
    )
    eyes = face(head, kind)
    body(torax, kind)
    scene.render.fps = 25
    scene.frame_start = 1
    scene.frame_end = 100
    for frame, angle in [(1, 0), (101, -2 * pi)]:
        hero.rotation_euler.z = angle
        hero.keyframe_insert(data_path="rotation_euler", index=2, frame=frame)
    for curve in hero.animation_data.action.fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"
    scene.frame_set(1)
    camera = studio(("171622", "d2884c", "fc8b42", "ffdfa9"), head, 10.19, 0.375, 3.561, 2.307, 59)

    def organize():
        cast = bpy.data.collections.new(identity + " · personaje")
        stage = bpy.data.collections.new("Estudio · iluminación y cámara")
        scene.collection.children.link(cast)
        scene.collection.children.link(stage)
        members = {hero, *hero.children_recursive}
        for obj in list(scene.objects):
            target = cast if obj in members else stage
            for group in list(obj.users_collection):
                group.objects.unlink(obj)
            target.objects.link(obj)
        cast.asset_mark()
        cast.asset_data.description = (
            "Robot de Guido · " + identity + " · articulaciones independientes. Giro de muestra en la escena."
        )
        for tag in ("Guido", "Robot", "Propuesta", kind):
            cast.asset_data.tags.new(tag)
        hero["estado"] = "diseño B3 elegido por Guido, en revisión de cuerpo"
        hero["modelo"] = kind
        for screen in bpy.data.screens:
            for area in screen.areas:
                if area.type == "VIEW_3D":
                    space = area.spaces.active
                    space.region_3d.view_perspective = "CAMERA"
                    space.overlay.show_overlays = False
                    space.shading.color_type = "MATERIAL"
                    space.shading.light = "STUDIO"
        bpy.ops.object.select_all(action="DESELECT")
        bpy.context.view_layer.objects.active = hero

    organize()
    if mode == "boceto":
        draw("plano-" + kind, 399, 9)
    elif mode == "final":
        draw("robot-" + kind, 924, 32, "vistas", True)
    elif mode == "vistas":
        for angle, name in [(0.355, "frente"), (-0.992, "perfil"), (-2.423, "dorso")]:
            scene.frame_set(1 + round(-angle * 100 / (2 * pi)) % 100)
            draw(name + "-" + kind, 406, 14, "vistas")

    elif mode == "giro":
        scene.cycles.use_adaptive_sampling = False
        scene.render.use_persistent_data = True
        scene.cycles.max_bounces = 4
        scene.cycles.glossy_bounces = 3
        for frame in range(1, 101):
            scene.frame_set(frame)
            draw("B3-%03d" % frame, 414, 8, "giros")
