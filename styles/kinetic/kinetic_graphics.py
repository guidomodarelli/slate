"""Bake short GSAP sprite sequences before masks, ink checks and worker serialization."""
import base64
import io
import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PIL import Image

from constants import FRAMES_PER_SECOND, SLAM_START_SCALE
from thresholds import KIT_FOLDER
from web_type import font_faces, svg_word
from text_layers import ENTRANCE_DIRECTIONS, WordBlock

KIT_TOOLS = Path(KIT_FOLDER) / "tools"
BATCH_SIZE = 40
# Radius reserved for CSS perspective, rotation and blur beyond the original sprite.
PADDING = 24


def _png_url(image):
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode("ascii")


def _entrances(blocks, enabled):
    for block in blocks:
        if isinstance(block, WordBlock):
            block._scaled_cache.clear()
            for word in block.words:
                word.motion_frames = {}
                if not enabled:
                    continue
                yield word.motion_frames, word.image, block.video_time_of(word.start), block.entrance_seconds, word.entrance, word if word.web_type else None
        elif hasattr(block, "entrance_sprite"):
            block.motion_frames = {}
            if not enabled:
                continue
            image, duration = block.entrance_sprite()
            yield block.motion_frames, image, block.start, duration, "icon", None


def _bake(batch, renderer, premium):
    markup, shots, targets = [], [], []
    fonts = {}
    width = height = 0
    for destination, image, start, duration, entrance, word in batch:
        first = max(0, math.floor(start * FRAMES_PER_SECOND + 1e-8) + 1)
        stop = math.ceil((start + duration) * FRAMES_PER_SECOND - 1e-8)
        if first >= stop:
            continue
        horizontal, vertical = ENTRANCE_DIRECTIONS.get(entrance, (0, 0))
        zoom = SLAM_START_SCALE if entrance == "slam" else 0.55 if entrance == "pop" else 1
        width = max(width, image.width)
        height = max(height, image.height)
        markup.append(svg_word(word, fonts, len(shots), premium) if word else f'<img class="kinetic-sprite" src="{_png_url(image)}">')
        shots.append(dict(index=len(targets), count=stop-first+int(bool(word)), delay=first / FRAMES_PER_SECOND - start,
                          duration=duration, horizontal=horizontal, vertical=vertical, zoom=zoom,
                          icon=entrance == "icon", fade=entrance == "fade"))
        targets.extend((destination, index) for index in range(first, stop))
        if word:
            targets.append((destination, image.size))
    if not targets:
        return
    script = f"const shots = {json.dumps(shots)}, rate = {FRAMES_PER_SECOND};" + """
    const sprites = root.querySelectorAll('.kinetic-sprite');
    shots.forEach((shot, index) => {
        const sprite = sprites[index];
        const start = shot.index / rate;
        const duration = shot.duration - shot.delay;
        const remaining = duration / shot.duration;
        const scale = 1 + (shot.zoom - 1) * remaining ** 3;
        const turn = shot.icon ? 65 : 32 * shot.horizontal;
        timeline.set(sprite, {visibility: 'visible'}, start);
        timeline.fromTo(sprite, {
            scale, rotationY: turn * remaining ** 2, rotationX: -32 * shot.vertical * remaining ** 2,
            rotationZ: shot.icon ? -12 * remaining : 0,
            filter: 'blur(' + (shot.icon ? 0 : 6 * remaining ** 2) + 'px)'
        }, {scale: 1, rotationY: 0, rotationX: 0, rotationZ: 0, filter: 'blur(0px)',
            duration, ease: 'power2.out', immediateRender: false}, start);
        const shine = sprite.querySelector('.shine');
        if (shine) {
            timeline.to(shine, {attr: {x1: 1.05, x2: 1.45}, duration, ease:'none'}, start);
        }
        const opacity = Math.min(1, (1 - remaining) * (shot.fade ? 1 : 3));
        timeline.fromTo(sprite, {opacity}, {opacity: 1, duration: duration * (shot.fade ? 1 : 0.4),
            ease: 'none', immediateRender: false}, start);
        timeline.set(sprite, {visibility: 'hidden'}, start + shot.count / rate);
    });
    """
    css = """.kinetic-sprite {position:absolute;inset:0;margin:auto;visibility:hidden;
               max-width:none;max-height:none;transform:perspective(1800px)}"""
    with TemporaryDirectory(prefix="kinetic-") as folder:
        files = renderer.render_frames(Path(folder), width=2*math.ceil(width*SLAM_START_SCALE/2)+2*PADDING,
                                       height=2*math.ceil(height*SLAM_START_SCALE/2)+2*PADDING,
                                       fps=FRAMES_PER_SECOND, frames=len(targets), markup="".join(markup),
                                       css=font_faces(fonts)+css, script=script)
        for (destination, index), path in zip(targets, files, strict=True):
            if isinstance(index, tuple):
                sprite_width, sprite_height = index
                with Image.open(path) as frame:
                    cropped = frame.crop(((frame.width - sprite_width) // 2,
                                          (frame.height - sprite_height) // 2,
                                          (frame.width + sprite_width) // 2,
                                          (frame.height + sprite_height) // 2))
                    destination["rest"] = cropped.convert("RGBA")
            else:
                destination[index] = path.read_bytes()


def prepare_graphics(blocks, *, premium=False):
    """Only the kit owns the browser runtime. Older kits keep their native renderer."""
    if str(KIT_TOOLS) not in sys.path:
        sys.path.append(str(KIT_TOOLS))
    try:
        import hyperframes
    except ModuleNotFoundError as error:
        if error.name != "hyperframes" or os.getenv("EKIA_HYPERFRAMES") == "on":
            raise
        hyperframes = None
    entrances = list(_entrances(blocks, hyperframes is not None and hyperframes.available()))
    for index in range(0, len(entrances), BATCH_SIZE):
        _bake(entrances[index:index+BATCH_SIZE], hyperframes, premium)


def sprite_at(frames, video_time):
    data = frames.get(round(video_time * FRAMES_PER_SECOND))
    if data:
        with Image.open(io.BytesIO(data)) as source:
            return source.convert("RGBA")
    return None
