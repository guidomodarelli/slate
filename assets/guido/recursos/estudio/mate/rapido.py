"""Native EEVEE matte plates. Stage lighting is separate from the approved mesh and its geometry."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from acabado import apply_matte


def configure(scene, samples=8):
    """Keep a transparent full-resolution foreground. Shadows are composed against the selected room."""
    apply_matte(scene)
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = samples
    scene.eevee.use_raytracing = False
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.compression = 6
    scene.render.use_persistent_data = True
    scene.render.use_border = False
    scene.render.use_stamp = False
    scene.render.fps = 25
