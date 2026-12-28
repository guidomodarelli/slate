"""Run both proof modes through the actual Kinetic layer compositor, renderer cache and MP4 muxer."""
import json
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np
import pytest

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))

from constants import FRAMES_PER_SECOND  # noqa: E402
from framing import Framing, FramingTimeline  # noqa: E402
from render import ReelPlan  # noqa: E402
from scenes import TakeScene  # noqa: E402
from text_layers import WordSpec, WordBlock, build_mixed_title  # noqa: E402
from thresholds import FFMPEG, FFPROBE  # noqa: E402
from visual_narrative.plan import AUTONOMY, DIAGNOSTIC  # noqa: E402
from visual_proofs import render_proof, review_layers  # noqa: E402


def composition(folder):
    video = folder / "source.mp4"
    command = [FFMPEG, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1080x1920:r=25:d=1",
               "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-pix_fmt", "yuv420p", "-c:v", "libx264",
               "-c:a", "aac", "-metadata", "title=Contenido para el editor", str(video)]
    subprocess.run(command, check=True)
    timeline = FramingTimeline([(0.0, Framing(1.05, 540, 960, push_per_second=0, source_point=(540, 960)))])
    blocks = [WordBlock(build_mixed_title([[WordSpec(value, 0)]], 850), (540, position), 1, exit_style="cut")
              for value, position in (("Entrada", 360), ("Explicación", 1100))]
    plan = ReelPlan(str(video), str(folder / "output.mp4"), [TakeScene(0, 1, timeline)], blocks, timeline, None,
                    silent_text=True, defocus_intro=False)
    story = [dict(id="toma", at=0, until=1, text=[
        dict(id="text-0001", value="Entrada", source="rotulo", role="identificativo"),
        dict(id="text-0002", value="Explicación", source="rotulo", role="explicativo")])]
    return plan, story


def test_real_compositor_keeps_an_identifier_and_drops_the_explanation_and_audio(tmp_path):
    plan, story = composition(tmp_path)
    count = FRAMES_PER_SECOND
    eyes = np.tile([540, 960], (count, 1))
    for mode in (AUTONOMY, DIAGNOSTIC):
        filtered = review_layers(plan, story, mode)
        path = render_proof(filtered, count, eyes, 1, mode)
        capture = cv2.VideoCapture(str(path))
        capture.set(cv2.CAP_PROP_POS_FRAMES, count // 2)
        success, frame = capture.read()
        capture.release()
        assert success
        data = json.loads(subprocess.check_output([FFPROBE, "-v", "error", "-show_entries",
                         "stream=codec_type,nb_frames:format_tags=title", "-of", "json", str(path)]))
        assert data["streams"] == [{"codec_type": "video", "nb_frames": str(count)}]
        assert not data.get("format", {}).get("tags", {}).get("title")
        assert frame[350:].max() < 25
        assert bool(frame[:350].max() > 128) == (mode == AUTONOMY)
    assert len(plan.text_blocks) == 2
    assert not Path(plan.output_path).exists()


def test_require_a_clean_replacement_for_baked_explanations(tmp_path):
    plan, story = composition(tmp_path)
    story[0]["text"].append(dict(id="baked", value="Párrafo", source="objeto", role="explicativo"))
    with pytest.raises(ValueError, match="capas originales"):
        review_layers(plan, story, AUTONOMY)
    replacement = TakeScene(0, 1, plan.framing_timeline)
    result = review_layers(plan, story, AUTONOMY, {"toma": replacement})
    assert result.scenes[0] is replacement
    assert plan.scenes[0] is not replacement
    story[0]["text"][0]["value"] = "Otra etiqueta"
    with pytest.raises(ValueError, match="cambió"):
        review_layers(plan, story, AUTONOMY, {"toma": replacement})
