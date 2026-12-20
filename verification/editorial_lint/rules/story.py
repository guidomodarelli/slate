"""Recheck the actual transcript against the intended viewer, including manually directed reels."""
from pathlib import Path
import json
import sys

from reel_contracts import WORDS_SUFFIX, companion_path, find_project_file
from thresholds import KIT_FOLDER
from ..model import WARNING, Finding, rule

WORKSPACE = Path(__file__).resolve().parents[3]
RULE_ID = "story.audience"


def review_words(output, words_file, title="", duration=None):
    """Only an explicit target enables these checks. Never pick a viewer from names in the transcript."""
    project = find_project_file(str(Path(output).parent))
    if not project or not Path(words_file).is_file():
        return []
    folder = Path(project).parent
    override = folder / "audience.json"
    try:
        fields = {}
        for line in Path(project).read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition(":")
            if value.strip():
                fields[key.strip().casefold()] = value.strip()
        profile = fields.get("para")
        if not override.is_file() and not profile:
            return []
        tools = str(Path(KIT_FOLDER) / "tools")
        if tools not in sys.path:
            sys.path.append(tools)
        from director.profile_data import identifier, local_path, read_record
        from editorial.anchors import phrases
        from editorial.narrative import review_cut
        from editorial.plan import validate_words
        if override.is_file():
            audience = read_record(local_path(folder.resolve(), override.name))
        else:
            path = local_path(WORKSPACE, "profiles", identifier(profile.casefold(), "para") + ".director.json")
            audience = read_record(path).get("preferences", {}).get("audience", {})
        if not audience:
            return []
        words = json.loads(Path(words_file).read_text(encoding="utf-8"))
        if not words:
            return []
        validate_words(words, duration if duration is not None else words[-1]["end"])
        return review_cut(words, phrases(words), audience, title)["findings"]
    except (ImportError, OSError, AttributeError, TypeError, ValueError, KeyError, IndexError) as error:
        return [{"code": "story.unavailable", "time": 0,
                 "advice": f"No se pudo revisar el público. Revisá la ficha, la transcripción y el kit. {error}"}]


def review_reel(reel, duration):
    return review_words(reel, companion_path(reel, WORDS_SUFFIX), duration=duration)


@rule(RULE_ID, "vocabulario, destinatario, beneficio, evidencia y pedido según la audiencia")
def check_story(context):
    return [Finding(RULE_ID, WARNING, f"{item['code']} en {item['time']:.2f} s", item["advice"],
                    ((item["time"], item["time"]),)) for item in context.narrative]
