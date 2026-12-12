"""Timed cutaways for external images or clips, including pre-rendered 3D graphics."""

from functools import lru_cache
from pathlib import Path
import subprocess

from PIL import Image, ImageOps

from constants import FRAMES_PER_SECOND
from layout_record import active_recorder
from motion import ease_out_cubic
from pixel_stage import DEFAULT_BACKGROUND_PIXEL, pixel_grid_background
from safe_layout import SAFE_CENTER_X, SAFE_LEFT, SAFE_RIGHT
from scenes import Scene, ScenePart, TalkingScene
from video_io import FFMPEG
from editorial.b_roll import STILL_IMAGES, frame_range, validate

# Leave space between the title at the top and two lines of captions at the bottom.
CONTENT_SIZE = (SAFE_RIGHT - SAFE_LEFT - 56, 570)
CONTENT_CENTER_Y = 810
INTRO_SCALE = 0.88


@lru_cache(maxsize=1)
def _backdrop():
    return pixel_grid_background(DEFAULT_BACKGROUND_PIXEL).convert("RGBA")


@lru_cache(maxsize=4)
def _image(path):
    with Image.open(path) as source:
        return ImageOps.exif_transpose(source).convert("RGBA")


class InsertScene(Scene):
    """Fit the whole frame into the free space, without compositing the source audio."""

    def __init__(self, entry, folder, index, duration):
        super().__init__(entry["start"], entry["end"])
        self.start_frame = round(self.start * FRAMES_PER_SECOND)
        self.path = Path(entry["path"])
        self.still = self.path.suffix.casefold() in STILL_IMAGES
        if not self.still:
            self._extract(folder / f"clip-{index}", duration)
        image = _image(self._frame(self.start))
        self.size = ImageOps.contain(image, CONTENT_SIZE).size

    def _extract(self, target, duration):
        # Decode once to temporary files. Workers draw frames out of order.
        self.start_frame, stop = frame_range(self.start, self.end, duration, FRAMES_PER_SECOND)
        count = stop - self.start_frame
        target.mkdir()
        width, height = CONTENT_SIZE
        filters = (
            f"fps={FRAMES_PER_SECOND},scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos,setsar=1"
        )
        command = [
            FFMPEG,
            "-v",
            "error",
            "-xerror",
            "-nostdin",
            "-i",
            str(self.path),
            "-map",
            "0:v:0",
            "-an",
            "-vf",
            filters,
            "-frames:v",
            str(count),
            "-start_number",
            "0",
            "-compression_level",
            "1",
            str(target / "%d.png"),
        ]
        subprocess.run(command, check=True)
        if not (target / f"{count - 1}.png").is_file():
            raise ValueError(f"Faltan cuadros en «{self.path}». Acortá su tramo de b_roll.")
        self.path = target

    def _frame(self, time):
        index = max(0, round(time * FRAMES_PER_SECOND) - self.start_frame)
        return self.path if self.still else self.path / f"{index}.png"

    def _box(self, time):
        scale = INTRO_SCALE + (1 - INTRO_SCALE) * ease_out_cubic(self.progress(time))
        width, height = (max(1, round(value * scale)) for value in self.size)
        left = round(SAFE_CENTER_X - width / 2)
        top = round(CONTENT_CENTER_Y - height / 2)
        return left, top, left + width, top + height

    def render(self, context):
        left, top, right, bottom = self._box(context.time)
        image = _image(self._frame(context.time))
        resample = Image.Resampling.NEAREST if self.still and image.width < self.size[0] else Image.Resampling.LANCZOS
        canvas = _backdrop().copy()
        canvas.alpha_composite(image.resize((right - left, bottom - top), resample), (left, top))
        recorder = active_recorder()
        if recorder is not None:
            recorder.record_camera((left, top, right, bottom), self._part_id("camera"))
        return canvas

    def layout_parts(self, time):
        return [ScenePart(self._part_id("insert"), "plano de apoyo", self._box(time))]


def build_scenes(entries, timeline, duration, folder):
    validate(entries, duration, FRAMES_PER_SECOND)
    scenes = []
    previous = 0.0
    for index, entry in enumerate(entries):
        if entry["start"] > previous:
            scenes.append(TalkingScene(previous, entry["start"], timeline))
        scenes.append(InsertScene(entry, folder, index, duration))
        previous = entry["end"]
    if previous < duration:
        scenes.append(TalkingScene(previous, duration, timeline))
    return scenes
