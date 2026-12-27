"""Blender camera, actuation and timing helpers for an editable studio take."""

from math import cos, radians, sin
import bpy
from mathutils import Vector
from escena import camera_at, key


def obj(name):
    return bpy.data.objects[name]


def relative(part, poses):
    """Each pose is (frame, offset, rotation in degrees, relative size) from the selected study."""
    start = part.location.copy()
    initial = part.rotation_euler.copy()
    size = part.scale.copy()
    for frame, delta, angles, ratio in poses:
        key(part, "location", frame, start + Vector(delta))
        key(part, "rotation_euler", frame, tuple(base + radians(angle) for base, angle in zip(initial, angles)))
        key(part, "scale", frame, size * ratio)


def size_at(part, poses):
    size = part.scale.copy()
    for frame, ratio in poses:
        key(part, "scale", frame, size * max(0.0001, ratio))


def show(part, start, end=None):
    if start > 1:
        key(part, "hide_render", 1, True)
        key(part, "hide_render", start - 1, True)
    key(part, "hide_render", start, False)
    if end is not None:
        key(part, "hide_render", end, False)
        key(part, "hide_render", end + 1, True)


def view(scene, poses):
    """Aim a lens using its actual horizontal field, with a single point of attention per pose."""
    camera = scene.camera
    camera.constraints.clear()
    camera.animation_data_clear()
    data = camera.data
    data.shift_x = data.shift_y = 0
    aim = []
    for frame, target, width, yaw, tilt in poses:
        distance = width * data.lens / data.sensor_width
        aim.append((frame, target, distance * cos(radians(tilt)), yaw, distance * sin(radians(tilt))))
    camera_at(scene, aim)


def wheels(car, turns):
    for part in car.children_recursive:
        if part.name.startswith("Rueda") and part.type == "EMPTY":
            for frame, distance in turns:
                key(part, "rotation_euler", frame, (0, distance / 0.46, 0))


def clean_curves():
    """Avoid any prop bouncing back past a contact while retaining a smooth arrival."""
    for action in bpy.data.actions:
        for curve in action.fcurves:
            for point in curve.keyframe_points:
                if point.interpolation == "BEZIER":
                    point.handle_left_type = point.handle_right_type = "AUTO_CLAMPED"
