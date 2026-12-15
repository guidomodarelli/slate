"""Reorders the projects of «3 Editados» into one folder per version (15/12/2026), moving files and rewriting the paths
that the JSON companions hold, so every reader (verifier, engine, uploader) still resolves them.

Layout it builds (names in reel_contracts.py):
  <project>/cortes/                transcripts and cuts of the raw files, with their companions
  <project>/[<piece>/]v<N>/        reel_v<N>.mp4 with ALL its companions, its .work folder and its review/ sheets
  <project>/pieces/v<N>/           hook1_v<N>.mp4, body_v<N>.mp4… of that version (pieces/old/* goes to v<N>/old/)
  <project>/[<piece>/]<name>/      a rendered video whose name has no version (autonoma.mp4): its own folder

What it never does: delete or overwrite a file, touch «2 Crudos», move what it cannot classify (it lists it) or leave a
version half moved (a group with any conflict stays where it was). Planning reads the disk and changes nothing;
applying executes the plan. Running it again on a migrated project plans nothing.

How a file is classified (by its stem, the name up to the first dot):
  - version: its stem ends in _v<N> (reel_v12, hook1_v10b), or it is a .mp4 with render companions (.layout.json,
    .sound.json, .director.json, .job.json, .editorial.json, .config.json) or a .work folder.
  - cut: it has a transcript, a cuts list, pauses, marks or eyes, and is not a version: it goes to cortes/.
  - anything else stays in place and is reported.
"""
import json
import os
import re
import shutil
from dataclasses import dataclass, field

import cutting_paths  # noqa: F401
from reel_contracts import (ARCHIVE_FOLDER, CUTS_FOLDER, PIECES_FOLDER, PROJECT_FILE_NAMES, REVIEW_SHEET_PATTERN,
                            WORK_SUFFIX, is_version_folder_name, relative_path)
from thresholds import REVIEW_FOLDER

# ── What a stem is ──
# A numbered version: <prefix>_v<N>[letter]. The prefix is «reel» (reel_v12), «reel_<piece>» (reel_h1_v1) or a name
# (hook1_v10, despues_v2).
VERSION_STEM_PATTERN = re.compile(r"(?P<prefix>.+)_(?P<label>v\d+[a-z]?)")
GENERIC_REEL_PREFIX = "reel"
PIECE_PREFIX = "reel_"
# A video of the engine has some of these companions; a cut of cut.py has none of them.
RENDER_MARKER_SUFFIXES = (".layout.json", ".sound.json", ".director.json", ".job.json", ".editorial.json", ".config.json")
CUT_MARKER_SUFFIXES = (".cuts.json", ".cortes.json", ".pauses.json", ".words.json", ".pause_marks.json", ".eyes.json")
VIDEO_SUFFIX = ".mp4"
FRAMES_FOLDER_PATTERN = re.compile(r"frames_(?P<label>v\d+[a-z]?)")
# Leftover folders of verification runs (3 Editados/<project>/check-Ab3dEf): to delete, never to migrate.
CHECK_FOLDER_PATTERN = re.compile(r"check-[A-Za-z0-9_-]{6}")
IGNORED_FOLDERS = ("__pycache__", ".git")
KEPT_FILE_SUFFIXES = (".py",)   # the plans of the project stay at its root
# JSON companions that never hold paths and can be large (words, layout, eyes): not read when rewriting paths.
PATH_FREE_SUFFIXES = (".words.json", ".layout.json", ".eyes.json")
# Keys that hold a path relative to their file even if what they point at does not exist anymore: they are rebased by
# arithmetic. Any other string is rewritten only if it resolves to something that exists or moves.
RELATIVE_PATH_KEYS = ("fuente", "transcripcion_fuente", "source", "motion_source", "transcript", "lista")
PATH_LIKE_PATTERN = re.compile(r"[\\/]|\.[A-Za-z0-9]{1,5}$")
JSON_SUFFIX = ".json"
JSON_ENCODING = "utf-8"
INDENT_PATTERN = re.compile(r"\n( +)\S")
ESCAPED_UNICODE_PATTERN = re.compile(r"\\u[0-9a-fA-F]{4}")
SPACED_SEPARATOR_PROBE_CHARACTERS = 2000


@dataclass(frozen=True)
class Move:
    """One file or folder to move. `group` ties together everything that must move or stay together."""
    source: str
    target: str
    is_folder: bool
    group: str


@dataclass
class Rewrite:
    """A JSON companion whose paths change: where it is now, where it ends up and its new text."""
    source: str
    target: str
    text: str
    changes: int


@dataclass
class ProjectPlan:
    name: str
    folder: str
    moves: list = field(default_factory=list)
    rewrites: list = field(default_factory=list)
    unclassified: list = field(default_factory=list)   # file paths relative to the project
    conflicts: list = field(default_factory=list)      # (what was left in place, why)
    check_folders: list = field(default_factory=list)  # to delete only with the explicit flag
    unreadable: list = field(default_factory=list)     # JSON that could not be read: its paths were not rewritten

    @property
    def is_empty(self):
        return not (self.moves or self.rewrites or self.check_folders)


# ── Classification ──
def _stem_of(name):
    return name.split(".", 1)[0]


def _is_version_stem(stem, suffixes, has_work_folder):
    if VERSION_STEM_PATTERN.fullmatch(stem):
        return True
    has_render_companion = any(suffix.endswith(RENDER_MARKER_SUFFIXES) for suffix in suffixes)
    return has_work_folder or (VIDEO_SUFFIX in suffixes and has_render_companion)


def _is_cut_stem(suffixes):
    return any(suffix.endswith(CUT_MARKER_SUFFIXES) for suffix in suffixes)


def version_folder_for(container, stem):
    """Where the files of a version stem go, given the folder they are in. Numbered stems of a pieces/ folder share the
    folder of their version; reel_v12 -> v12; reel_h1_v1 -> h1/v1; a stem with no version -> a folder of its own."""
    match = VERSION_STEM_PATTERN.fullmatch(stem)
    if match is None:
        return container if os.path.basename(container) == stem else os.path.join(container, stem)
    prefix, label = match.group("prefix"), match.group("label")
    if os.path.basename(container) == PIECES_FOLDER or prefix == GENERIC_REEL_PREFIX:
        return os.path.join(container, label)
    piece = prefix[len(PIECE_PREFIX):] if prefix.startswith(PIECE_PREFIX) else prefix
    return os.path.join(container, piece, label)


class _Scan:
    """What one planning pass found in a project."""

    def __init__(self, project_folder, skipped_folders=()):
        self.project_folder = project_folder
        self.skipped_folders = set(skipped_folders)   # check-* folders: neither moved nor listed
        self.moves = []
        self.unclassified = []

    def relative(self, path):
        return relative_path(path, self.project_folder)

    def move(self, source, target_folder, group, is_folder=False):
        target = os.path.join(target_folder, os.path.basename(source))
        if os.path.normcase(os.path.abspath(source)) != os.path.normcase(os.path.abspath(target)):
            self.moves.append(Move(source, target, is_folder, group))

    def leave(self, path):
        self.unclassified.append(self.relative(path))


def _scan_folder(scan, folder, container=None, archive=False):
    """Classify what is in `folder` and recurse. `container` is the folder whose layout the files follow when `folder`
    is an archive (pieces/old): their version folders are the ones of pieces/."""
    container = container or folder
    stems, sub_folders, frame_folders, review_folder = {}, [], [], None
    for entry in sorted(os.scandir(folder), key=lambda item: item.name):
        name = entry.name
        if entry.is_symlink():
            scan.leave(entry.path)
        elif entry.is_dir(follow_symlinks=False):
            if (name in IGNORED_FOLDERS or name == CUTS_FOLDER or is_version_folder_name(name)
                    or entry.path in scan.skipped_folders):
                continue
            if name.endswith(WORK_SUFFIX) and name != WORK_SUFFIX:
                stems.setdefault(name[:-len(WORK_SUFFIX)], []).append((entry.path, True))
            elif name == REVIEW_FOLDER:
                review_folder = entry.path
            elif FRAMES_FOLDER_PATTERN.fullmatch(name):
                frame_folders.append(entry.path)
            else:
                sub_folders.append(entry.path)
        elif name in PROJECT_FILE_NAMES or name.endswith(KEPT_FILE_SUFFIXES):
            continue
        elif not _stem_of(name):
            scan.leave(entry.path)
        else:
            stems.setdefault(_stem_of(name), []).append((entry.path, False))

    version_folders = {}   # stem -> its destination folder
    for stem, members in sorted(stems.items()):
        suffixes = [os.path.basename(path)[len(stem):] for path, _ in members]
        has_work = any(is_folder for _, is_folder in members)
        if _is_version_stem(stem, suffixes, has_work):
            destination = version_folder_for(container, stem)
            if archive:
                destination = os.path.join(destination, ARCHIVE_FOLDER)
            version_folders[stem] = destination
            for path, is_folder in members:
                scan.move(path, destination, group=destination + "|" + stem, is_folder=is_folder)
        elif _is_cut_stem(suffixes):
            destination = os.path.join(container, CUTS_FOLDER)
            for path, is_folder in members:
                scan.move(path, destination, group=destination + "|" + stem, is_folder=is_folder)
        else:
            for path, _ in members:
                scan.leave(path)

    if review_folder is not None:
        _scan_review_folder(scan, review_folder, version_folders)
    for frames in frame_folders:
        label = FRAMES_FOLDER_PATTERN.fullmatch(os.path.basename(frames)).group("label")
        destinations = {destination for stem, destination in version_folders.items()
                        if VERSION_STEM_PATTERN.fullmatch(stem) and VERSION_STEM_PATTERN.fullmatch(stem).group("label") == label}
        if len(destinations) == 1:
            destination = destinations.pop()
            scan.move(frames, destination, group=destination + "|" + os.path.basename(frames), is_folder=True)
        else:
            scan.leave(frames)
    for sub_folder in sub_folders:
        if not archive and os.path.basename(sub_folder) == ARCHIVE_FOLDER and os.path.basename(folder) == PIECES_FOLDER:
            _scan_folder(scan, sub_folder, container=folder, archive=True)
        else:
            _scan_folder(scan, sub_folder)


def _scan_review_folder(scan, review_folder, version_folders):
    for entry in sorted(os.scandir(review_folder), key=lambda item: item.name):
        match = REVIEW_SHEET_PATTERN.fullmatch(entry.name) if entry.is_file(follow_symlinks=False) else None
        destination = version_folders.get(match.group("stem")) if match else None
        if destination is None:
            scan.leave(entry.path)
        else:
            scan.move(entry.path, os.path.join(destination, REVIEW_FOLDER),
                      group=destination + "|" + match.group("stem"))


# ── Where everything ends up, and the paths inside the JSON companions ──
class PathMap:
    """Old absolute path -> new absolute path, for a moved file or anything inside a moved folder."""

    def __init__(self, moves):
        self._targets = {os.path.normpath(move.source): os.path.normpath(move.target) for move in moves}

    def __bool__(self):
        return bool(self._targets)

    def sources(self):
        return list(self._targets)

    def new_path(self, path):
        path = os.path.normpath(path)
        current, tail = path, []
        while True:
            if current in self._targets:
                return os.path.join(self._targets[current], *reversed(tail)) if tail else self._targets[current]
            parent = os.path.dirname(current)
            if parent == current:
                return path
            tail.append(os.path.basename(current))
            current = parent


class _PathRewriter:
    """Rewrites the strings of a JSON document that point at moved files, as seen from the file's new folder."""

    def __init__(self, path_map, project_folder):
        self.path_map = path_map
        self.project_folder = os.path.normpath(project_folder)
        sources = sorted(path_map.sources(), key=len, reverse=True)
        self.embedded = re.compile("|".join(re.escape(source) for source in sources)) if sources else None
        self.changes = 0

    def rewrite(self, node, old_folder, new_folder, key=None):
        if isinstance(node, dict):
            return {name: self.rewrite(value, old_folder, new_folder, name) for name, value in node.items()}
        if isinstance(node, list):
            return [self.rewrite(value, old_folder, new_folder, key) for value in node]
        if isinstance(node, str):
            rewritten = self._string(node, old_folder, new_folder, key)
            self.changes += rewritten != node
            return rewritten
        return node

    def _string(self, value, old_folder, new_folder, key):
        if self.embedded is not None and self.project_folder in value:   # absolute paths, also inside a message
            return self.embedded.sub(lambda match: self.path_map.new_path(match.group(0)), value)
        if not value or os.path.isabs(value) or "\n" in value or not PATH_LIKE_PATTERN.search(value):
            return value
        resolved = os.path.normpath(os.path.join(old_folder, value))
        if key not in RELATIVE_PATH_KEYS and not os.path.lexists(resolved):
            return value
        rebased = relative_path(self.path_map.new_path(resolved), new_folder)
        return value if os.path.normpath(rebased) == os.path.normpath(value) else rebased


def _dump_like(document, original_text):
    """The document as text, with the indentation, separators and escapes of the original, so the diff is the paths."""
    indent = INDENT_PATTERN.search(original_text)
    spaced = '": ' in original_text[:SPACED_SEPARATOR_PROBE_CHARACTERS]
    text = json.dumps(document, ensure_ascii=bool(ESCAPED_UNICODE_PATTERN.search(original_text)),
                      indent=len(indent.group(1)) if indent else None,
                      separators=None if indent or spaced else (",", ":"))
    return text + ("\n" if original_text.endswith("\n") else "")


def _plan_rewrites(plan, path_map):
    rewriter = _PathRewriter(path_map, plan.folder)
    for folder, folder_names, file_names in os.walk(plan.folder):
        folder_names[:] = [name for name in folder_names
                           if name not in IGNORED_FOLDERS and os.path.join(folder, name) not in plan.check_folders]
        for name in sorted(file_names):
            if not name.endswith(JSON_SUFFIX) or name.endswith(PATH_FREE_SUFFIXES):
                continue
            source = os.path.join(folder, name)
            try:
                with open(source, encoding=JSON_ENCODING) as handle:
                    original_text = handle.read()
                document = json.loads(original_text)
            except (OSError, ValueError):
                plan.unreadable.append(relative_path(source, plan.folder))
                continue
            target = path_map.new_path(source)
            rewriter.changes = 0
            rewritten = rewriter.rewrite(document, folder, os.path.dirname(target))
            if rewriter.changes:
                plan.rewrites.append(Rewrite(source, target, _dump_like(rewritten, original_text), rewriter.changes))


# ── Planning ──
def _drop_conflicting_groups(plan):
    """A group (everything of one version or one cut) moves whole or stays whole: if any target is taken, or two files
    want the same target, nothing of that group moves."""
    claimed = {}
    for move in plan.moves:
        claimed.setdefault(os.path.normcase(move.target), []).append(move)
    blocked = {}
    for move in plan.moves:
        if os.path.lexists(move.target):
            blocked[move.group] = f"«{relative_path(move.target, plan.folder)}» ya existe"
        elif len(claimed[os.path.normcase(move.target)]) > 1:
            blocked[move.group] = f"dos archivos irían a «{relative_path(move.target, plan.folder)}»"
    for group, reason in sorted(blocked.items()):
        plan.conflicts.append((group.split("|", 1)[1] + " (" + relative_path(group.split("|", 1)[0], plan.folder) + ")", reason))
    plan.moves = [move for move in plan.moves if move.group not in blocked]


def plan_project(project_folder):
    """The plan to reorder one project folder. Reads the disk; changes nothing."""
    project_folder = os.path.abspath(project_folder)
    plan = ProjectPlan(os.path.basename(project_folder), project_folder)
    plan.check_folders = sorted(entry.path for entry in os.scandir(project_folder)
                                if entry.is_dir(follow_symlinks=False) and CHECK_FOLDER_PATTERN.fullmatch(entry.name))
    scan = _Scan(project_folder, plan.check_folders)
    _scan_folder(scan, project_folder)
    plan.moves = scan.moves
    plan.unclassified = scan.unclassified
    _drop_conflicting_groups(plan)
    _plan_rewrites(plan, PathMap(plan.moves))
    return plan


def plan_projects(edited_folder):
    """One plan per project folder of «3 Editados» (its subfolders, in name order)."""
    return [plan_project(entry.path) for entry in sorted(os.scandir(edited_folder), key=lambda item: item.name)
            if entry.is_dir(follow_symlinks=False) and entry.name not in IGNORED_FOLDERS]


# ── Applying ──
def _write_text(path, text):
    """Replace the file with new text without ever leaving it half written."""
    temporary = path + ".organizing"
    with open(temporary, "w", encoding=JSON_ENCODING, newline="") as handle:
        handle.write(text)
    os.replace(temporary, path)


def _remove_empty_folders(folders):
    """Remove, deepest first, the folders the moves left empty (never one with something inside)."""
    for folder in sorted(folders, key=len, reverse=True):
        try:
            os.rmdir(folder)
        except OSError:
            pass


def apply_plan(plan, delete_check_folders=False):
    """Execute a project plan. A JSON that moves is written complete at its new place before its old copy goes away; a
    file is renamed (same disk: nothing is copied); nothing existing is replaced. Returns the folders it deleted."""
    deleted = []
    if delete_check_folders:
        for folder in plan.check_folders:
            shutil.rmtree(folder)
            deleted.append(folder)
    rewrites = {rewrite.source: rewrite for rewrite in plan.rewrites}
    emptied = set()
    for move in plan.moves:
        if os.path.lexists(move.target):
            raise FileExistsError(f"organize_projects: «{move.target}» ya existe: no se pisa (origen «{move.source}»)")
        os.makedirs(os.path.dirname(move.target), exist_ok=True)
        rewrite = rewrites.pop(move.source, None)
        if rewrite is not None:
            _write_text(move.target, rewrite.text)
            os.unlink(move.source)
        else:
            os.rename(move.source, move.target)
        emptied.add(os.path.dirname(move.source))
    path_map = PathMap(plan.moves)
    for rewrite in rewrites.values():   # JSON that stays, or that travels inside a moved folder (.work)
        _write_text(path_map.new_path(rewrite.source), rewrite.text)
    _remove_empty_folders(emptied)
    return deleted
