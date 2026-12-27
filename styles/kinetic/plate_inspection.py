"""Inspect a Blender plate once per content hash. Recompute the timing of every cut on every run."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
from math import ceil
import os

import cv2
import numpy as np
from PIL import Image, __version__ as pillow_version

from constants import CANVAS_SIZE, FRAMES_PER_SECOND
from disk_cache import cache_key, cached_array, source_fingerprint
from editorial_lint.constants import EDGE_MIN_SECONDS, PIXELATE_ANALYSIS_SIZE
from editorial_lint.edge_motion import EdgeMotion

# Bound the number of decoded RGBA images held at the same time on a laptop.
MAX_READERS = 4
SIDES = ("izquierdo", "derecho", "superior", "inferior")
CLEAR, FRAGMENT, OBJECT = range(3)
MAX_FRAGMENT_SHARE = .05
MIN_FRAGMENT_PIXELS = 8
MIN_ALPHA = 40
MIN_GAP_FRAMES = 2
DIGEST_LENGTH = sha256().digest_size


def ordered_map(operation, items):
    """Preserve the exact original order, including intentional duplicate frames."""
    workers = min(len(items), MAX_READERS, os.cpu_count() or 1)
    if workers < 2:
        return tuple(map(operation, items))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return tuple(pool.map(operation, items))


def digest_frame(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").digest()


def _edge_contacts(alpha, box):
    """Distinguish a tiny disconnected fragment from an intentional close-up touching an edge."""
    left, top, right, bottom = box
    contacts = np.zeros(len(SIDES), dtype=np.uint8)
    if left and top and right < alpha.width and bottom < alpha.height:
        return contacts
    pixels = np.asarray(alpha.resize(PIXELATE_ANALYSIS_SIZE, Image.Resampling.BOX))
    _, _, bounds, _ = cv2.connectedComponentsWithStats((pixels > MIN_ALPHA).astype(np.uint8))
    for x, y, width, height, area in bounds[1:]:
        if area < MIN_FRAGMENT_PIXELS:
            continue
        strength = FRAGMENT if area <= pixels.size * MAX_FRAGMENT_SHARE else OBJECT
        touches = (x == 0, x + width == pixels.shape[1], y == 0, y + height == pixels.shape[0])
        for side, present in enumerate(touches):
            if present:
                contacts[side] = max(contacts[side], strength)
    return contacts


def _sample(image, box):
    alpha = image.getchannel("A")
    if box == (0, 0, *CANVAS_SIZE) and alpha.getextrema()[0] == 255:
        thumbnail = image.convert("L").resize(PIXELATE_ANALYSIS_SIZE, Image.Resampling.BOX)
        return np.asarray(thumbnail).ravel()
    return _edge_contacts(alpha, box)


def _read_sample(frame, scene, frames, fingerprint):
    digest = scene.sequence_signature[frame - frames.start]
    key = cache_key(digest, fingerprint, CANVAS_SIZE, PIXELATE_ANALYSIS_SIZE, pillow_version, cv2.__version__)

    def decode():
        image, box = scene._frame(frame / FRAMES_PER_SECOND)
        pixels = _sample(image, box)
        checksum = np.frombuffer(sha256(digest + pixels.tobytes()).digest(), dtype=np.uint8)
        return np.concatenate((checksum, pixels))

    data = cached_array("blender_plate", key, decode)
    valid_sizes = {len(SIDES), PIXELATE_ANALYSIS_SIZE[0] * PIXELATE_ANALYSIS_SIZE[1]}
    if (not isinstance(data, np.ndarray) or data.dtype != np.uint8 or data.ndim != 1
            or data.size - DIGEST_LENGTH not in valid_sizes
            or data[:DIGEST_LENGTH].tobytes() != sha256(digest + data[DIGEST_LENGTH:].tobytes()).digest()):
        data = decode()
    return data[DIGEST_LENGTH:]


def _returns(contacts, start):
    minimum = ceil(EDGE_MIN_SECONDS * FRAMES_PER_SECOND)
    for side, name in enumerate(SIDES):
        last_contact = first = None
        for index, sample in enumerate([*contacts, None], start):
            state = None if sample is None else sample[side]
            if first is not None and state != FRAGMENT:
                if state != OBJECT and index - first >= minimum:
                    yield name, first / FRAMES_PER_SECOND, index / FRAMES_PER_SECOND
                first = None
            if state is None:
                last_contact = None
            elif state != CLEAR:
                if state == FRAGMENT and last_contact is not None and index - last_contact > MIN_GAP_FRAMES:
                    first = index
                last_contact = index


def inspect_plates(scene, frames):
    """Cache inputs only. An edit can change where or how long the very same pixels appear."""
    fingerprint = source_fingerprint("blender_stage", "plate_inspection")
    unique = dict(zip(scene.sequence_signature, frames, strict=True))

    def inspect(frame):
        return _read_sample(frame, scene, frames, fingerprint)

    samples = dict(zip(unique, ordered_map(inspect, tuple(unique.values())), strict=True))
    motion = EdgeMotion()
    contacts = []
    for frame, digest in zip(frames, scene.sequence_signature, strict=True):
        sample = samples[digest]
        if sample.size == len(SIDES):
            contacts.append(sample)
        else:
            motion.observe(frame, sample.reshape(PIXELATE_ANALYSIS_SIZE[::-1]), scene.layout_scene)
            contacts.append(None)
    return motion.intervals(FRAMES_PER_SECOND), tuple(_returns(contacts, frames.start))
