"""Editorial linter types: what each rule measures, what it finds and the rule registry."""
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .direction import ReelPreferences

from results import ERROR, INFO, WARNING  # noqa: F401  (re-exported for the rules)

RULE_ID_SEPARATOR = "."

# Which pieces a rule judges
ANY_PIECE = "any"
ON_CAMERA = "on camera"
MOTION_GRAPHICS = "motion graphics"      # nobody on camera: voxel 3D, or 2D with kinetic text

# The layer a rule asks for. If the project leaves it out on purpose, the finding is only informational.
CAMERA_LAYER, GRAPHICS_LAYER, SOUND_LAYER = "camera", "graphics", "sound"


@dataclass(frozen=True)
class Finding:
    """A rule problem: what is missing, in which seconds and how to fix it with the engine."""
    rule_id: str
    severity: str
    message: str
    fix: str
    seconds: tuple = ()        # ((from, to), ...) of what was measured, to display it


@dataclass
class LintContext:
    """Everything the rules measure, read once. A datum that could not be read is None: the rule that needs it
    says it could not measure instead of passing."""
    duration: float
    fps: float
    size: tuple
    elements: tuple                      # layout_checks.Element
    sound: dict = None                   # <reel>.sound.json
    pixelate_times: list = None          # seconds with a pixelate measured in the video, or None if not measured
    exceptions: dict = field(default_factory=dict)   # rule id -> reason, from project.txt
    kept_breaths: list = None            # [(video start, video end, raw name)] measured in the raw files, or None
    continuity: list = field(default_factory=list)   # (join time, warning) or None without clean audio
    narrative: list = field(default_factory=list)
    motion_graphics: bool = False
    has_layout: bool = True              # False: a 3D piece, whose engine writes no layout
    rests: list = None                   # [(start, end)] with a still image, or None if not measured
    camera_moves: bool = True
    protected: bool = False
    hyperframes: bool = False
    transitions: tuple = ()
    reel_preferences: "ReelPreferences | None" = None
    recurring_background: tuple | None = ()
    stretched_edges: tuple | None = ()
    transcript_path: str | None = None
    graphic_holds: tuple | None = None   # None when only layout geometry is available

    def of_kind(self, kind):
        return [element for element in self.elements if element.kind == kind]


@dataclass(frozen=True)
class Rule:
    id: str
    summary: str
    check: callable
    scope: str = ANY_PIECE
    needs_layout: bool = False
    layer: str = None

    def applies_to(self, context):
        if self.needs_layout and not context.has_layout:
            return False
        return self.scope == ANY_PIECE or (self.scope == MOTION_GRAPHICS) == context.motion_graphics


REGISTRY = []


def rule(rule_id, summary, scope=ANY_PIECE, needs_layout=False, layer=None):
    """Registers the rule: the function receives a LintContext and returns a list of Finding. `scope` limits it to
    pieces with or without a person on camera; `needs_layout` skips it when the engine wrote no layout; `layer` is the one it asks for."""
    def register(function):
        if RULE_ID_SEPARATOR not in rule_id or any(existing.id == rule_id for existing in REGISTRY):
            raise ValueError(f"editorial_lint.model.rule: id inválido o repetido «{rule_id}»")
        REGISTRY.append(Rule(rule_id, summary, function, scope, needs_layout, layer))
        return function
    return register


def span_text(spans, limit=4):
    """Formats "2.0-4.5 s, 9.0-12.0 s" to list the stretches of a finding."""
    shown = ", ".join(f"{start:.1f}–{end:.1f} s" for start, end in spans[:limit])
    return shown + (f" y {len(spans) - limit} más" if len(spans) > limit else "")
