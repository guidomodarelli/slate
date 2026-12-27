"""Detect an object's motion copied all the way to a frame edge."""
from itertools import groupby
from operator import itemgetter

import numpy as np

from .constants import (EDGE_BAND_WIDTH, EDGE_MAX_GRADIENT, EDGE_MAX_MEAN_DEPTH_RANGE,
                        EDGE_MAX_SPREAD, EDGE_MIN_CHANGE, EDGE_MIN_SECONDS)


def _repeated_motion(previous, current):
    """A blurred extension changes along the edge, almost identically across its depth."""
    change = current - previous
    return (np.ptp(change.mean(axis=1)) >= EDGE_MIN_CHANGE
            and np.max(np.ptp(change, axis=1)) <= EDGE_MAX_SPREAD
            and np.mean(np.ptp(current, axis=1)) <= EDGE_MAX_MEAN_DEPTH_RANGE
            and np.max(np.abs(np.diff(current, axis=0))) <= EDGE_MAX_GRADIENT)


class EdgeMotion:
    """Keep the last four narrow strips only. Never carry motion across cuts or skipped frames."""
    def __init__(self):
        self.previous = None
        self.hits = []

    def observe(self, index, gray, shot):
        if shot is None:
            self.previous = None
            return
        bands = [view[:, :EDGE_BAND_WIDTH].astype(np.float32)
                 for view in (gray, gray[:, ::-1], gray.T, gray.T[:, ::-1])]
        if self.previous is not None:
            last, identity, previous = self.previous
            if last + 1 == index and identity == shot:
                for side, (before, after) in enumerate(zip(previous, bands)):
                    if _repeated_motion(before, after):
                        self.hits.append((shot, side, index))
        self.previous = index, shot, bands

    def intervals(self, fps):
        """Return sustained runs on the same edge, in seconds on the edit's timeline."""
        spans = set()
        for _, matches in groupby(sorted(self.hits), key=itemgetter(0, 1)):
            indices = (index for _, _, index in matches)
            for _, run in groupby(enumerate(indices), key=lambda pair: pair[1] - pair[0]):
                frames = [index for _, index in run]
                if len(frames) >= EDGE_MIN_SECONDS * fps:
                    spans.add((frames[0] / fps, (frames[-1] + 1) / fps))
        return tuple(sorted(spans))
