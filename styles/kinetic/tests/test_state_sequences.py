"""Two states of one object share a shot through a breath, at any moment of the video."""
import sys
from pathlib import Path

from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import kinetic_paths  # noqa: E402,F401  (adds the kit's tools/ to the path)
from auto_inserts import _sequences  # noqa: E402

HELP = "CÓMO: revisá _sequences en styles/kinetic/auto_inserts.py y editorial/timing.py del kit."


def _groups(folder, start, pause, second=("filed", "query")):
    path = folder / "state.png"
    Image.new("RGBA", (40, 40), (0, 0, 0, 0)).save(path)
    image = Image.open(path).copy()
    image.paste((90, 200, 120, 255), (10, 10, 30, 30))
    image.save(path)
    turn = round(start + 1 + pause / 1000, 3)
    entries = [dict(path=str(path), start=start, end=start + 1), dict(path=str(path), start=turn, end=turn + 1)]
    names = [("open", "query"), second]
    states = {(entry["start"], entry["end"]): dict(id=name, family=family) for entry, (name, family) in zip(entries, names)}
    return [len(group) for group in _sequences(entries, states)]


@pytest.mark.parametrize("pause", (0, 319, 320, 321, 349, 350, 351, 390, 450, 600))
def test_a_breath_never_splits_the_same_object(tmp_path, pause):
    groups = {start: _groups(tmp_path, start, pause) for start in (0, 1, 2)}
    assert groups == {0: [2], 1: [2], 2: [2]}, (
        f"ERROR: con {pause} ms los planos quedaron {groups}. POR QUÉ: el objeto desaparece y vuelve a entrar mientras la "
        f"voz respira. {HELP}")


@pytest.mark.parametrize("pause, second", [(700, ("filed", "query")), (100, ("other", "car")), (100, ("open", "query"))])
def test_a_long_pause_or_another_object_starts_its_own_shot(tmp_path, pause, second):
    groups = {start: _groups(tmp_path, start, pause, second) for start in (0, 1, 2)}
    assert groups == {0: [1, 1], 1: [1, 1], 2: [1, 1]}, (
        f"ERROR: los planos quedaron {groups}. POR QUÉ: dos temas distintos se verían como uno que cambia. {HELP}")
