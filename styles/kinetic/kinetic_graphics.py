"""Bake short GSAP sprite sequences before masks, ink checks and worker serialization."""
import base64
import io
import math

from PIL import Image

import kinetic_paths  # noqa: F401
import hyperframes
from constants import FRAMES_PER_SECOND, SLAM_START_SCALE
from web_type import font_faces, svg_word
from text_layers import ENTRANCE_DIRECTIONS, WordBlock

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


def _cells(entrances, renderer, premium):
    """One still pose per frame of each entrance, plus the resting pose of the words drawn by the browser."""
    cells, targets, fonts = [], [], {}
    for destination, image, start, duration, entrance, word in entrances:
        first = max(0, math.floor(start * FRAMES_PER_SECOND + 1e-8) + 1)
        stop = math.ceil((start + duration) * FRAMES_PER_SECOND - 1e-8)
        if first >= stop:
            continue
        horizontal, vertical = ENTRANCE_DIRECTIONS.get(entrance, (0, 0))
        zoom = SLAM_START_SCALE if entrance == "slam" else 0.55 if entrance == "pop" else 1
        width, height = (2 * math.ceil(side * SLAM_START_SCALE / 2) + 2 * PADDING for side in image.size)
        markup = (svg_word(word, fonts, renderer.CELL_ID, premium) if word
                  else f'<img class="kinetic-sprite" src="{_png_url(image)}">')
        shot = dict(duration=duration, delay=first / FRAMES_PER_SECOND - start, horizontal=horizontal, vertical=vertical,
                    zoom=zoom, icon=entrance == "icon", fade=entrance == "fade")
        # Rounding away the float noise of the start times lets a repeated word reuse its poses.
        shot = {name: round(value, 6) if isinstance(value, float) else value for name, value in shot.items()}
        frames = range(first, stop)
        for index in frames:
            cells.append(renderer.Cell(width, height, markup, {**shot, "time": round((index - first) / FRAMES_PER_SECOND, 6)}))
            targets.append((destination, index, None))
        if word:
            cells.append(renderer.Cell(width, height, markup, {**shot, "time": round(len(frames) / FRAMES_PER_SECOND, 6)}))
            targets.append((destination, "rest", image.size))
    return cells, targets, fonts


POSE = """
    const sprite = node.querySelector('.kinetic-sprite');
    const duration = state.duration - state.delay;
    const remaining = duration / state.duration;
    const scale = 1 + (state.zoom - 1) * remaining ** 3;
    const turn = state.icon ? 65 : 32 * state.horizontal;
    const entrance = gsap.timeline({paused: true});
    entrance.fromTo(sprite, {
        scale, rotationY: turn * remaining ** 2, rotationX: -32 * state.vertical * remaining ** 2,
        rotationZ: state.icon ? -12 * remaining : 0,
        filter: 'blur(' + (state.icon ? 0 : 6 * remaining ** 2) + 'px)'
    }, {scale: 1, rotationY: 0, rotationX: 0, rotationZ: 0, filter: 'blur(0px)', duration, ease: 'power2.out'}, 0);
    const shine = sprite.querySelector('.shine');
    if (shine) entrance.to(shine, {attr: {x1: 1.05, x2: 1.45}, duration, ease: 'none'}, 0);
    const opacity = Math.min(1, (1 - remaining) * (state.fade ? 1 : 3));
    entrance.fromTo(sprite, {opacity}, {opacity: 1, duration: duration * (state.fade ? 1 : 0.4), ease: 'none'}, 0);
    entrance.time(state.time);
"""
CSS = ".kinetic-sprite{position:absolute;inset:0;margin:auto;max-width:none;max-height:none;transform:perspective(1800px)}"


def _bake(entrances, renderer, premium):
    cells, targets, fonts = _cells(entrances, renderer, premium)
    if not cells:
        return False
    layers = renderer.render_cells(cells, css=font_faces(fonts) + CSS, pose=POSE)
    for (destination, index, size), layer in zip(targets, layers, strict=True):
        if size is None:
            destination[index] = layer
            continue
        with Image.open(io.BytesIO(layer)) as frame:
            left, top = ((whole - side) // 2 for whole, side in zip(frame.size, size))
            destination[index] = frame.crop((left, top, left + size[0], top + size[1])).convert("RGBA")
    return True


def prepare_graphics(blocks, *, premium=False):
    """The kit owns the browser runtime. Without it (EKIA_HYPERFRAMES) Pillow draws the entrances."""
    entrances = list(_entrances(blocks, hyperframes.available()))
    baked = _bake(entrances, hyperframes, premium)
    return baked and any(word.motion_frames for block in blocks if isinstance(block, WordBlock)
                         for word in block.words)


def sprite_at(frames, video_time):
    data = frames.get(round(video_time * FRAMES_PER_SECOND))
    if data:
        with Image.open(io.BytesIO(data)) as source:
            return source.convert("RGBA")
    return None
