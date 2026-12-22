"""Eye detections in the coordinates of the rendered frame."""

import numpy as np

from constants import CANVAS_HEIGHT, CANVAS_WIDTH, FRAMES_PER_SECOND

# YuNet predicts at these three strides on a BGR square with the portrait centered inside.
INPUT_SIDE = 640
SCALE = CANVAS_HEIGHT / INPUT_SIDE
IMAGE_WIDTH = round(CANVAS_WIDTH / SCALE)
PAD_LEFT = (INPUT_SIDE - IMAGE_WIDTH) // 2
STRIDES = (8, 16, 32)
MIN_SCORE = 0.75
MAX_MISSING = round(0.25 * FRAMES_PER_SECOND)


class MissingSubject(ValueError):
    """The recording cannot use the talking-head style."""


def detect_landmarks(heads):
    """Decode the best YuNet detection following OpenCV's FaceDetectorYN coordinate convention."""
    best = None
    best_score = MIN_SCORE
    for stride in STRIDES:
        scores = np.sqrt(np.clip(heads[f"cls_{stride}"] * heads[f"obj_{stride}"], 0, 1)).ravel()
        index = scores.argmax()
        if scores[index] < best_score:
            continue
        row, column = divmod(index, INPUT_SIDE // stride)
        offsets = heads[f"kps_{stride}"][0, index, :4].reshape(2, 2)
        eyes = ((offsets + [column, row]) * stride - [PAD_LEFT, 0]) * SCALE
        if np.all(eyes >= 0) and np.all(eyes < [CANVAS_WIDTH, CANVAS_HEIGHT]):
            best_score = scores[index]
            best = eyes.mean(axis=0), float(np.linalg.norm(eyes[1] - eyes[0]))
    return best


def complete_track(centers, cuts):
    """Interpolate short gaps only inside each shot, never through a cut."""
    result = np.empty((len(centers), 2), dtype=np.float32)
    boundaries = [0, *sorted({index for index in cuts if 0 < index < len(centers)}), len(centers)]
    for first, stop in zip(boundaries, boundaries[1:]):
        hits = [index for index in range(first, stop) if centers[index] is not None]
        if not hits or max(np.diff([first - 1, *hits, stop])) - 1 > MAX_MISSING:
            raise MissingSubject(
                f"No se pudo seguir un rostro a partir del plano de {first / FRAMES_PER_SECOND:.2f} s. "
                "Usá el estilo ekia para un video sin una persona visible."
            )
        for axis in (0, 1):
            result[first:stop, axis] = np.interp(range(first, stop), hits, [centers[index][axis] for index in hits])
    return result


def measure_eyes(video, duration, cuts, progress=None):
    """Measure each frame of this cut, in the renderer's aspect ratio and coordinate system."""
    centers, spans = detect_eyes(video, duration, progress)
    track = complete_track(centers, [round(time * FRAMES_PER_SECOND) for time in cuts])
    return track, float(np.median(spans))


def detect_eyes(video, duration, progress=None):
    """(the eye center of each frame, or None where there is no face; the eye spans of the ones found)."""
    try:
        import onnxruntime as runtime
    except ImportError as error:
        raise RuntimeError(
            "YuNet necesita onnxruntime==1.31.1 en el Python del kit. En Mac requiere macOS 14 o posterior y Apple Silicon. En otros Mac usá el estilo ekia."
        ) from error
    from director.model_files import Source, cached_file, cache_directory
    from video_io import FrameReader

    source = Source(
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/"
        "f12e12798e8314f7c074a6656816c048dcc95b7a/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    )
    path = cached_file(cache_directory(), source, progress)
    options = runtime.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = runtime.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])
    names = [tensor.name for tensor in session.get_outputs()]
    centers, spans = [], []
    pixels = np.zeros((1, 3, INPUT_SIDE, INPUT_SIDE), dtype=np.float32)
    reader = FrameReader(video, (IMAGE_WIDTH, INPUT_SIDE), FRAMES_PER_SECOND)
    try:
        for index in range(int(duration * FRAMES_PER_SECOND)):
            pixels[0, :, :, PAD_LEFT : PAD_LEFT + IMAGE_WIDTH] = reader.read()[:, :, ::-1].transpose(2, 0, 1)
            heads = dict(zip(names, session.run(None, {"input": pixels})))
            position = detect_landmarks(heads)
            centers.append(None if position is None else position[0])
            if position is not None:
                spans.append(position[1])
    finally:
        reader.close()
    return centers, spans
