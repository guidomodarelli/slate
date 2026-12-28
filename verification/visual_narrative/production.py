"""Use the same story contract before spending frames and on the finished export."""
import json
from pathlib import Path

from reel_contracts import (WORD_END_KEY, WORD_START_KEY, WORD_TEXT_KEY, unique_fields, versioned_reel)
from .plan import _words, check_story, require, story_path


def read_record(path):
    if not path.is_file():
        raise ValueError(f"falta {path.name}. La evaluación sigue provisional")
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)


def _check_sync(scene, words):
    """Keep a declared gesture on screen through the word that completes it."""
    cue = scene.get("hold_until")
    if cue is None:
        return
    require(cue, ("phrase",), scene["id"] + " · fin del gesto")
    phrase = _words(cue["phrase"])
    tokens = [(token, word) for word in words for token in _words(word[WORD_TEXT_KEY])]
    matches = []
    for index in range(len(tokens) - len(phrase) + 1):
        group = tokens[index:index + len(phrase)]
        if [token for token, _ in group] == phrase:
            matches.append((group[0][1][WORD_START_KEY], group[-1][1][WORD_END_KEY]))
    occurrence = cue.get("occurrence", 1 if len(matches) == 1 else None)
    if type(occurrence) is not int or not 1 <= occurrence <= len(matches):
        raise ValueError(f"{scene['id']} · indicá una aparición real e inequívoca de «{cue['phrase']}»")
    start, end = matches[occurrence - 1]
    if start < scene["at"] or end > scene["until"]:
        raise ValueError(f"{scene['id']} · sostené el gesto de «{cue['phrase']}» desde {start:g} hasta {end:g} s")


def check_recording(story, words, duration, *, silent):
    if not silent and not words:
        raise ValueError("Falta la transcripción para contrastar el gancho hablado.")
    openings = None if silent else [" ".join(word[WORD_TEXT_KEY] for word in words)]
    scenes = check_story(story, duration=duration, openings=openings, silent=silent)
    for scene in scenes:
        _check_sync(scene, words)
    return scenes


def before_render(destination, transcript, duration, *, silent=False):
    """An attempt can use its owning version's plan. Tests and isolated pieces have no editorial gate."""
    video = Path(destination).absolute()
    path = story_path(video)
    if not (path.is_file() or versioned_reel(video) or versioned_reel(video.resolve())):
        return None
    if not path.is_file():
        raise ValueError(f"Prepará {path.name} desde plantillas/relato.json antes de renderizar. "
                         "Primero verificá las acciones, después la voz y las capas de esta versión.")
    story = read_record(path)
    words = [] if silent else read_record(Path(transcript))
    return check_recording(story, words, duration, silent=silent)
