"""Comparar la tinta del actor quieto y en movimiento a la cadencia del reel."""
from dataclasses import replace
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kinetic_paths  # noqa: F401
from pixel_direction import ConceptStage
from pixel_stage import PixelStageScene, StageActor


def _layer(stage, actor, time):
    image, left, top = stage._sprite(actor, time)
    layer = Image.new("RGBA", (1000, 1150))
    layer.paste(image, (left, top))
    return np.asarray(layer)


def _soft_edges(layer):
    alpha = layer[:, :, 3]
    return np.count_nonzero((alpha > 0) & (alpha < 255))


def test_only_a_quick_pop_or_exit_gets_a_trail_and_the_check_stays_crisp():
    stage = ConceptStage("result", 0., 1.8)
    animated, = stage.actors
    still = replace(animated, motion_blur=False)
    for time in (.04, .08, 1.68):
        assert _soft_edges(_layer(stage, animated, time)) > _soft_edges(_layer(stage, still, time))
    for time in (.32, .46, .8, 1.35):
        np.testing.assert_array_equal(_layer(stage, animated, time), _layer(stage, still, time))
    assert not stage.layout_parts(0.) and not stage.layout_parts(1.79)


def test_horizontal_travel_exposes_only_the_axis_of_motion_and_respects_speed():
    def actor(distance):
        return StageActor("review_page", ((.5, (280, 620)), (1., (280+distance, 620))),
                          0., pixel_size=8, bob=False, motion_blur=True)

    stage = PixelStageScene(0., 2., [actor(385)])
    fast, slow = actor(385), actor(12)
    sharp = _layer(stage, replace(fast, motion_blur=False), .58)
    moving = _layer(stage, fast, .58)
    assert _soft_edges(moving) > _soft_edges(sharp)
    np.testing.assert_array_equal(moving[:, :, 3].any(axis=1), sharp[:, :, 3].any(axis=1))
    np.testing.assert_array_equal(_layer(stage, slow, .58), _layer(stage, replace(slow, motion_blur=False), .58))
    np.testing.assert_array_equal(_layer(stage, fast, 1.2), _layer(stage, replace(fast, motion_blur=False), 1.2))
