"""Use camera animation rendered in Blender in place of storyboard drawings, retaining Kinetic timing."""
from functools import lru_cache
from itertools import groupby
from pathlib import Path

from PIL import Image

import kinetic_paths  # noqa: F401
from blender_library import SHOT_FIELD, asset_root, check_shots
from constants import CANVAS_SIZE, FRAMES_PER_SECOND
from editorial_lint.constants import EDGE_MIN_SECONDS, MAX_GRAPHIC_HOLD_SECONDS
from folder_layout import folder_for
from editorial_lint.context import project_fields
from reel_contracts import version_destination
from plate_inspection import digest_frame, inspect_plates, ordered_map
from editorial_lint.direction import reel_preferences
from layout_record import record_volume
from pixel_stage import PixelStageScene, defocused_footage
from reel_contracts import EDITED_FOLDER, SCENE_LINK, WORK_SUFFIX
from scenes import GraphicCutaway, ScenePart, scene_frames
from split_stage import SplitStage


@lru_cache(maxsize=2)
def _read_frame(path, modified, digest):
    """Share the decoded pixels between composition and layout for the same frame."""
    with Image.open(path) as source:
        if source.size != CANVAS_SIZE or "A" not in source.getbands():
            raise ValueError(f"Blender, exportá {path.name} en RGBA con tamaño {CANVAS_SIZE}.")
        image = source.convert("RGBA")
    box = image.getchannel("A").getbbox()
    if not box:
        raise ValueError(f"Blender, el cuadro {path.name} está vacío. Ajustá la entrada o salida del plano.")
    return image, box


class BlenderShot(GraphicCutaway):
    """A full-canvas transparent animation. The seconds are on the final edit and frames start at 0001.png."""

    use_footage = True
    check_artwork = True

    def __init__(self, start, end, shot, folder, label):
        super().__init__(start, end)
        self.blender_shot = shot
        self.layout_scene = shot.partition("|")[0].strip()
        self.label = label
        self.folder = Path(folder)
        self._frame_digests = ()
        self._edge_intervals = None
        self.edge_returns = ()
        if not scene_frames(self):
            raise ValueError(f"Blender, el plano «{shot}» no contiene cuadros.")

    def _path(self, frame):
        return self.folder / f"{frame - scene_frames(self).start + 1:04d}.png"

    def check_files(self, *, version_folder=None):
        """Bind each frame to this edit and include its contents in the segment cache key."""
        def read(frame):
            path = self._path(frame)
            if version_folder is not None and not path.resolve().is_relative_to(version_folder):
                raise ValueError(f"Blender, «{self.layout_scene}/{path.name}» está fuera de esta versión. "
                                 "Reutilizá el modelo de la biblioteca y exportá el plano en la carpeta de trabajo actual.")
            try:
                return digest_frame(path)
            except (FileNotFoundError, IsADirectoryError) as error:
                raise ValueError(f"Blender, falta {self.folder.name}/{path.name} de «{self.layout_scene}» "
                                 f"en {frame/FRAMES_PER_SECOND:.2f} s.") from error
        previous = self._frame_digests
        self._frame_digests = ordered_map(read, scene_frames(self))
        if previous == self._frame_digests:
            return False
        self._edge_intervals = None
        self.edge_returns = ()
        return True

    @property
    def sequence_signature(self):
        """Ordered PNG identities from the same read used to invalidate the render cache."""
        return self._frame_digests

    def held_frames(self):
        """Locate identical Blender frames before composition. Other layers can still advance the shot."""
        first = scene_frames(self).start
        for _, group in groupby(self.sequence_signature):
            count = sum(1 for _ in group)
            if count >= FRAMES_PER_SECOND * MAX_GRAPHIC_HOLD_SECONDS:
                yield first / FRAMES_PER_SECOND, (first + count) / FRAMES_PER_SECOND
            first += count

    def inspect_edges(self):
        """Inspect stretched opaque borders and fragments on transparent layers before mixing."""
        frames = scene_frames(self)
        if self._edge_intervals is not None:
            return self._edge_intervals
        if len(frames) - 1 < EDGE_MIN_SECONDS * FRAMES_PER_SECOND:
            return ()
        if not self.sequence_signature:
            self.check_files()
        self._edge_intervals, self.edge_returns = inspect_plates(self, frames)
        return self._edge_intervals

    def _frame(self, time):
        if not self._frame_digests:  # A split measures its artwork when constructed, before preflight.
            self.check_files()
        frame = round(time * FRAMES_PER_SECOND)
        path = self._path(frame)
        digest = self._frame_digests[frame - scene_frames(self).start]
        return _read_frame(path, path.stat().st_mtime_ns, digest)

    def split_layer(self, time, *, measure):
        """Give the speaker split the actual foreground, without a second backdrop or unscaled bounds."""
        image, box = self._frame(time)
        return self._part_id("modelo"), self.label, None if measure else image.crop(box), box

    def render(self, context):
        image, _ = self._frame(context.time)
        canvas = defocused_footage(context)
        canvas.alpha_composite(image)
        record_volume(self.blender_shot)
        return canvas

    def layout_parts(self, time):
        _, box = self._frame(time)
        return [ScenePart(self._part_id("modelo"), self.label, box)]


def _storyboard(element, assets):
    """The native planner can still use its vocabulary to suggest timing, movements and sound effects."""
    from auto_inserts import FloatingIcon, InsertScene
    from overlays import FollowTap, LevelUpBurst, RobotRun, RobotTeach, RobotWave, StopwatchSpin
    from prop_overlays import PixelProp, PixelPropSequence, PromptBubble, SpinningGears
    from system_scene import SystemScene

    if isinstance(element, (PixelStageScene, SystemScene, RobotWave, RobotTeach, RobotRun, StopwatchSpin,
                            LevelUpBurst, FollowTap, PixelProp, PixelPropSequence, SpinningGears, PromptBubble)):
        return True
    if isinstance(element, (FloatingIcon, InsertScene)):
        sources = [item["path"] for item in element.states] if isinstance(element, InsertScene) else [element.path]
        for source in sources:
            resolved = Path(source).resolve()
            for root in {assets.resolve(), Path(__file__).resolve().parents[2] / "assets"}:
                if resolved.is_relative_to(root):
                    parts = resolved.relative_to(root).parts
                    if parts and (parts[0] in ("game", "hands", "props", "robot", "objects")
                                  or parts[1:2] in (("recursos",), ("fondos",))):
                        return True
    return False


def prepare_automatic_shots(plan):
    """Bind directed concepts to their own camera takes without moving captions, accents or cuts."""
    from pixel_direction import ConceptStage

    fields = project_fields(plan.output_path)
    if not fields:
        return
    shots = [value for key, value in fields if key == SHOT_FIELD]
    slots = [(index, scene, scene_frames(scene)) for index, scene in enumerate(plan.scenes)
             if isinstance(scene, ConceptStage)]
    root = folder_for(version_destination(plan.output_path).with_suffix(WORK_SUFFIX), "trabajo", "escenas")
    if len(slots) != len(shots):
        ranges = ", ".join(f"{frames.start}-{frames.stop}" for _, _, frames in slots)
        raise ValueError(f"El plan y project.txt difieren en la cantidad de planos de Blender "
                         f"({len(slots)} frente a {len(shots)}). Revisá las carpetas de {root.name} "
                         f"({ranges or 'sin escenas'}).")
    for (index, scene, frames), shot in zip(slots, shots):
        folder = root / f"{frames.start}-{frames.stop}"
        label = "robotito" if "robot_head" in scene.layout_scene.split(SCENE_LINK) else scene.layout_scene
        plan.scenes[index] = BlenderShot(scene.start, scene.end, shot, folder, label)


def check_blender_plan(plan):
    """Reject old illustrations, unapproved models and identical takes before decoding the recording."""
    fields = project_fields(plan.output_path)
    entries = [*plan.scenes, *plan.text_blocks]
    layers = [getattr(entry, "scene", entry) for entry in entries]
    shots = [layer.blender_shot for layer in layers if hasattr(layer, "blender_shot")]
    if fields or EDITED_FOLDER in Path(plan.output_path).absolute().parts:
        assets = asset_root(plan.output_path)
        for layer in layers:
            if _storyboard(layer, assets):
                raise ValueError(f"Queda una ilustración del plan en {layer.start:.2f} s. "
                                 "Sustituila por una escena original de Blender antes de renderizar.")
    preferences = reel_preferences(fields)
    require_approval = preferences.approve_models
    selected = check_shots(plan.output_path, fields, shots, approval_required=require_approval)
    destination = version_destination(plan.output_path)
    version_folder = destination.parent.resolve() if EDITED_FOLDER in destination.parts else None
    sources = set()
    sequences = set()
    for entry, layer in zip(entries, layers):
        if isinstance(layer, BlenderShot):
            if require_approval:
                selected.check_label(layer.layout_scene, layer.label)
            source = layer.folder.resolve()
            changed = layer.check_files(version_folder=version_folder)
            if layer.layout_scene in selected.demonstrations and len(set(layer.sequence_signature)) < 2:
                raise ValueError(f"La demostración «{layer.layout_scene}» queda inmóvil en {layer.start:.2f} s. "
                                 f"Mostrá la acción prevista «{selected.demonstrations[layer.layout_scene]}».")
            if changed and isinstance(entry, SplitStage):
                entry.fit_graphic()
            if source in sources or layer.sequence_signature in sequences:
                raise ValueError(f"Se repite la misma secuencia de Blender en {layer.start:.2f} s. Cambiá la escena.")
            sources.add(source)
            sequences.add(layer.sequence_signature)
            if preferences.dynamic:
                for start, end in layer.held_frames():
                    print(f"  · aviso: [graphics.hold] «{layer.layout_scene}» repite la misma imagen de "
                          f"{start:.2f} a {end:.2f} s. Revisá si la acción continúa antes de exportar.", flush=True)
            if version_folder is not None and not isinstance(entry, SplitStage):
                for start, end in layer.inspect_edges():
                    print(f"  · aviso: Blender, «{layer.layout_scene}» tiene un posible borde estirado "
                          f"de {start:.2f} a {end:.2f} s. Revisá la salida y ajustá la cámara.", flush=True)
                for side, start, end in layer.edge_returns:
                    print(f"  · aviso: Blender, en «{layer.layout_scene}» reaparece un fragmento en el borde "
                          f"{side} de {start:.2f} a {end:.2f} s. Comprobá la salida en el plano completo.", flush=True)
