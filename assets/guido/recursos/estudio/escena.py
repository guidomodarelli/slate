"""Load only the selected collections when building scenes for this profile."""

from pathlib import Path
from hashlib import sha256
import json
import bpy
from mathutils import Vector
from math import radians, sin, cos, pi as pi

LIBRARY = Path(__file__).resolve().parents[1]
INDEX = json.loads((LIBRARY / "catalogo.json").read_text())["assets"]


def path_for(code):
    entry = INDEX[code]
    assert entry["status"] == "aprobado" and entry["approval"], code
    file = LIBRARY / entry["model"]
    assert sha256(file.read_bytes()).hexdigest() == entry["sha256"]
    return file


def prepare(code, frames, transparent=False):
    bpy.ops.wm.open_mainfile(filepath=str(path_for(code)), load_ui=False, use_scripts=False)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.fps = 25
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100
    scene.render.engine = "CYCLES"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.use_persistent_data = True
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.30
    scene.render.film_transparent = transparent
    scene.render.filepath = "//cuadros/"
    scene.cycles.samples = 12
    scene.cycles.max_bounces = 4
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.05
    scene.camera.data.sensor_fit = "HORIZONTAL"
    scene.camera.data.lens = 55
    scene.camera.data.dof.aperture_fstop = 7.6
    if transparent:
        for part in scene.objects:
            if part.name == "Ciclorama continuo":
                part.visible_camera = False
    (collection,) = [part for part in bpy.data.collections if part.asset_data]
    (hero,) = [part for part in collection.all_objects if part.parent is None]
    hero.animation_data_clear()
    return scene, hero


def selected(code):
    with bpy.data.libraries.load(str(path_for(code)), link=False, assets_only=True) as (available, target):
        target.collections = [name for name in available.collections if name.startswith(code + " · ")]
    (group,) = target.collections
    bpy.context.scene.collection.children.link(group)
    (root,) = [part for part in group.all_objects if part.parent is None]
    root.animation_data_clear()
    return root


def key(target, property_name, frame, value):
    setattr(target, property_name, value)
    target.keyframe_insert(data_path=property_name, frame=frame)


def stage(target, poses):
    for frame, position, angles, size in poses:
        key(target, "location", frame, position)
        key(target, "rotation_euler", frame, tuple(radians(value) for value in angles))
        key(target, "scale", frame, (size,) * 3)


def camera_at(scene, poses):
    focus = bpy.data.objects.new("Foco de la toma", None)
    scene.collection.objects.link(focus)
    camera = scene.camera
    camera.data.dof.focus_object = focus
    aim = camera.constraints.new("TRACK_TO")
    aim.target = focus
    aim.track_axis = "TRACK_NEGATIVE_Z"
    aim.up_axis = "UP_Y"
    for frame, target, dist, angle, rise in poses:
        key(focus, "location", frame, target)
        camera_point = Vector(target) + Vector((dist * sin(radians(angle)), -dist * cos(radians(angle)), rise))
        key(camera, "location", frame, camera_point)


def save(scene, name, *, variant=None):
    """Keep the original editable take when publishing a new variant of that action."""
    folder = LIBRARY / "escenas" / name
    folder.mkdir(exist_ok=True, parents=True)
    scene.frame_set(1)
    # The animation already owns the materials. Keep Blender's optional "append" references portable too.
    assert "FINISHED" in bpy.ops.file.make_paths_relative()
    assert "FINISHED" in bpy.ops.wm.save_as_mainfile(
        filepath=str(folder / ((variant or name) + ".blend")), compress=True, relative_remap=True
    )
    assert scene.render.filepath.startswith("//cuadros/"), scene.render.filepath
    assert all(path.startswith("//") for path in bpy.utils.blend_paths(absolute=False, packed=False))
