"""A physical film plane with the A2 wheel axes in its own coordinates."""

from math import radians
from mathutils import Vector
from escena import key, stage
from direccion import wheels, show
from puesta import mount, prop
from proyeccion import film
from contactos import FILM_SURFACE, PHONE_TRANSFER_FRAME

# Rubber extends this distance below the modelling origin of the A2 collection.
TREAD_OFFSET = 0.007


def carrier(name, length, width, holes, size, steps, *, last=None):
    """Bank the whole assembly. Rolling is relative to the film, independent of camera motion."""
    axis = mount(name)
    material = mount("Soporte de la película", parent=axis)
    film(
        FILM_SURFACE,
        material,
        lambda ratio: ((ratio - 0.5) * length, 0, 0),
        lambda ratio: width,
        (0, 0, 1),
        "205383",
        holes,
    )
    if last:
        for part in material.children:
            show(part, 1, last)
    clip = prop("A2", (0, 0, 0), parent=axis)
    stage(clip, [(number, (x, 0, size * TREAD_OFFSET), (0, 0, 0), size) for number, x in steps])
    wheels(clip, [(number, (x - steps[0][1]) / size) for number, x in steps])
    return axis


def first_run():
    track = carrier(
        "Película del ejemplo",
        7.482,
        1.416,
        37,
        0.315,
        [(1, -0.41), (14, -0.348), (29, -0.196), (44, -0.089), (59, -0.002), (71, 0.065), (85, 0.093)],
    )
    stage(
        track,
        [
            (1, (-5.096, -0.65, 1.19), (16, 8, 8), 0.416),
            (12, (-2.517, -0.846, 1.048), (22, 4, -3), 0.974),
            (29, (-1.04, -0.947, 1.051), (23, 5, -9), 1),
            (44, (-0.526, -0.982, 1.021), (24, 1, -12), 1.026),
            (58, (-0.178, -1.068, 1.075), (20, -3, -16), 0.976),
            (69, (-0.115, -1.119, 1.083), (18, -1, -20), 0.921),
            (85, (-0.044, -1.248, 1.097), (16, 2, -28), 0.872),
        ],
    )
    return track


def next_run(scene, screen, phone):
    track = carrier(
        "Siguiente película",
        3.04,
        1.732,
        13,
        0.42,
        [(1, -0.219), (15, -0.156), (27, -0.052), (42, 0)],
        last=PHONE_TRANSFER_FRAME - 1,
    )
    stage(
        track,
        [
            (1, (-4.851, -1.398, 0.65), (16, 7, -12), 1.094),
            (12, (-2.102, -1.69, 0.493), (21, 3, -10), 1.053),
            (22, (-0.881, -1.836, 0.684), (21, -7, -12), 1.042),
            (32, (0.025, -1.916, 1.307), (22, -15, -15), 0.917),
            (41, (0.813, -1.362, 2.696), (18, -8, -19), 0.759),
            (PHONE_TRANSFER_FRAME, (0.678, -0.791, 3.008), (11, 4, -21), 0.72),
        ],
    )
    for number in range(PHONE_TRANSFER_FRAME + 1, scene.frame_end + 1):
        scene.frame_set(number)
        point = screen.matrix_world @ Vector((0, -0.435, 0.499))
        if number < 51:
            point.z -= (51 - number) * 0.025
        key(track, "location", number, point)
        key(track, "rotation_euler", number, (radians(12), radians(5), radians(-23)))
        key(track, "scale", number, (0.228 * phone.scale.x / 0.42,) * 3)
    return track
