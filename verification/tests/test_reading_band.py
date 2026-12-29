"""Compare one phrase at three heights without a private recording."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from layout_checks import Element, Layout, check_instagram_zones, check_reading_band, reading_windows
from results import OK, WARNING


def sample(top, *focus):
    words = tuple(Element(f"text-0001-{index:02d}", "text", label,
                          {frame: (280, top + index * 100, 800, top + index * 100 + 80)
                           for frame in range(30)}) for index, label in enumerate(("No pagues", "20 pesos")))
    return Layout((1080, 1920), 20, 30, (*words, *focus), False)


def test_reading_is_independent_of_instagram_and_uses_the_whole_phrase():
    for top in (260, 860, 1250):
        layout = sample(top)
        assert check_instagram_zones(layout).status == OK
        result = check_reading_band(layout)
        assert result.status == (OK if top == 860 else WARNING)
        assert "No pagues 20 pesos" in result.detail
    assert check_reading_band(Layout((1920, 1080), 20, 30, sample(260).elements, False)).status == OK


def test_moving_face_and_action_have_a_neighbouring_position():
    for kind, scene in (("face", None), ("graphic", "demo"), ("graphic", None)):
        focus = Element("focus", kind, "botón y dedo", {frame: (410+frame, 870, 710, 1000)
                                                         for frame in range(10, 20)}, scene=scene)
        assert check_reading_band(sample(860, focus)).status == WARNING
        assert check_reading_band(sample(1060, focus)).status == OK


def test_effective_reading_is_continuous_and_requires_every_word():
    from dataclasses import replace
    first, last = sample(860).elements
    animated = replace(last, unstable=frozenset(range(12)) | frozenset(range(18, 30)))
    stable, = reading_windows((first, last), 20)
    brief, = reading_windows((first, animated), 20)
    assert stable.nominal == brief.nominal == 1.5
    assert stable.useful == 1.5 and brief.useful == .3
    assert "0.30" in brief.detail and "1.50" in brief.detail
    masked = replace(last, behind_person=True, visible={frame: float(frame != 14) for frame in range(30)})
    interrupted, = reading_windows((first, masked), 20)
    assert interrupted.useful == .75
