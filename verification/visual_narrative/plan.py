"""Shared visual story contract for script, storyboard, composition and release."""
import math
import re
from pathlib import Path

from layout_checks import text_words
from reel_contracts import KIND_TEXT, STORY_SUFFIX, text_block_of
from thresholds import HOOK_SECONDS
from .exchange import check_exchanges, check_fields

DURATION_TOLERANCE_SECONDS = .04
AUTONOMY = "autonomy"
DIAGNOSTIC = "independence"
COMPLETE = "completa"
ROLES = ("identificativo", "informativo", "explicativo", "redundante")
SOURCES = ("objeto", "rotulo", "mensaje", "subtitulo", "transcripcion", "interfaz")
DEPENDENCIES = ("independiente", "baja", "media", "alta", "critica")
IDEA = ("message", "understanding", "emotion", "memory", "change", "situation", "benefit")
HOOK = ("frame", "action", "focus", "curiosity", "payoff")
SELF_CHECK = ("problem", "connection", "transformation", "result", "interest", "blind_spot", "revision")
VISUAL_SCENE = ("goal", "action", "focus", "understood", "emotion", "curiosity", "framing", "continuity", "load")
LAYER_FIELDS = ("narration", "sound")
TEXT_FIELDS = ("purpose", "without", "simplify")
UNFINISHED = {"sí", "si", "bien", "listo", "ok", "n/a", "pendiente", "a definir", "por completar",
              "no aplica", "por definir", "no sé", "aprobado", "revisado", "sin datos", "ninguno"}


def story_path(video):
    return Path(video).with_suffix(STORY_SUFFIX)


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def clean(value):
    return " ".join(value.casefold().split()) if isinstance(value, str) else ""


def require(record, keys, where):
    """Reject empty fields and checklist ticks masquerading as observations."""
    if not isinstance(record, dict):
        raise ValueError(f"{where} requiere un registro")
    for key in keys:
        value = re.sub(r"^[\W_]+|[\W_]+$", "", clean(record.get(key)))
        if value in UNFINISHED or not any(char.isalnum() for char in value):
            raise ValueError(f"{where} · completá {key}")


def text_visible(element, mode):
    """Apply the same functional policy to Blender labels and overlays."""
    if mode not in (AUTONOMY, DIAGNOSTIC, COMPLETE):
        raise ValueError("Elegí autonomía, independencia o experiencia completa")
    if mode == COMPLETE:
        return element["role"] != "redundante" or element["keep"]
    if mode == DIAGNOSTIC or element["source"] in ("subtitulo", "transcripcion"):
        return False
    return element["role"] in ("identificativo", "informativo")


def check_text(element, where):
    require(element, ("id", *TEXT_FIELDS), where)
    if not isinstance(element.get("value"), str) or not element["value"].strip():
        raise ValueError(f"{where} · falta el contenido visible")
    if element.get("role") not in ROLES or element.get("source") not in SOURCES:
        raise ValueError(f"{where} · clasificá la función y el origen del texto")
    for key in ("glance", "competes", "substitutes"):
        if type(element.get(key)) is not bool:
            raise ValueError(f"{where} · evaluá {key} en la escena")
    if element["role"] == "redundante" and type(element.get("keep")) is not bool:
        raise ValueError(f"{where} · decidí si aporta claridad, accesibilidad o énfasis")
    if element["source"] == "subtitulo" and not text_visible(element, COMPLETE):
        raise ValueError(f"{where} · conservá los subtítulos accesibles en la entrega")
    if text_visible(element, AUTONOMY) and not element["glance"]:
        raise ValueError(f"{where} · requiere lectura sostenida, simplificalo o tratá la explicación por separado")
    if text_visible(element, COMPLETE) and (element["competes"] or element["substitutes"]):
        require(element, ("resolution",), where + " · resolvé la competencia o la acción ausente")


def delivered(element):
    """Whether a text of the inventory stays in the final video."""
    return text_visible(element, COMPLETE)


def check_dependency(scene, where):
    level = scene.get("dependency")
    if level not in DEPENDENCIES:
        raise ValueError(f"{where} · clasificá la dependencia verbal")
    if level in ("alta", "critica"):
        require(scene, ("justification", "alternative"), where + " · corregí o justificá la dependencia")
    return level


def _words(value):
    return re.findall(r"\w+", clean(value))


def check_hook(hook, opening=None, *, silent=False):
    require(hook, HOOK, "gancho visual")
    if not number(hook.get("at")) or not 0 <= hook["at"] < HOOK_SECONDS:
        raise ValueError("ubicá el gesto del gancho dentro de los primeros dos segundos")
    if silent:
        require(hook, ("silent_reason",), "pieza muda")
        return
    require(hook, ("spoken",), "gancho verbal")
    if opening is not None:
        phrase = _words(hook["spoken"])
        if not phrase or _words(opening)[:len(phrase)] != phrase:
            raise ValueError("el gancho verbal debe comenzar con las palabras reales de esta apertura")


def check_story(plan, *, duration=None, openings=None, silent=False, visual_only=False):
    """Allow silent boards first, then require the complementary layers before production."""
    require(plan, ("creator",), "plan visual")
    require(plan.get("idea"), IDEA, "idea")
    require(plan.get("self_check"), SELF_CHECK, "autocontrol previo a la voz")
    hooks = plan.get("hooks")
    if not isinstance(hooks, list) or len(hooks) != (len(openings) if openings is not None else 1):
        raise ValueError("prepará un gancho visual por apertura")
    for index, hook in enumerate(hooks):
        if visual_only:
            require(hook, HOOK, "gancho visual")
        else:
            check_hook(hook, openings[index] if openings is not None else None, silent=silent)
    scenes = plan.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("falta la secuencia de acciones observables")
    previous_end = 0
    identifiers, text_ids = set(), set()
    for index, scene in enumerate(scenes, 1):
        where = f"escena {index}"
        require(scene, ("id", *VISUAL_SCENE), where)
        name = clean(scene["id"])
        if name in identifiers:
            raise ValueError(f"{where} · escena repetida, elegí otro identificador")
        identifiers.add(name)
        start, end = scene.get("at"), scene.get("until")
        if not number(start) or not number(end) or start != previous_end or end <= start:
            raise ValueError(f"{where} · revisá la duración y el empalme en {previous_end:g} s")
        previous_end = end
        if type(scene.get("essential")) is not bool:
            raise ValueError(f"{where} · indicá si es esencial para el relato")
        if visual_only:
            continue
        require(scene, LAYER_FIELDS, where)
        check_dependency(scene, where)
        if not isinstance(scene.get("text"), list):
            raise ValueError(f"{where} · inventariá el texto, aunque la lista quede vacía")
        for entry in scene["text"]:
            check_text(entry, where)
            key = clean(entry["id"])
            if key in text_ids:
                raise ValueError(f"{where} · se repite el identificador de texto {key}")
            text_ids.add(key)
        check_fields(scene, where, require, delivered)
    if not visual_only:
        check_exchanges(scenes, require, delivered, mandatory=openings is not None)
    if any(not number(hook.get("at")) or not 0 <= hook["at"] < min(HOOK_SECONDS, previous_end) for hook in hooks):
        raise ValueError("el gesto del gancho debe existir en los dos primeros segundos del video")
    if duration is not None and not math.isclose(duration, previous_end, abs_tol=DURATION_TOLERANCE_SECONDS):
        raise ValueError(f"el plan cubre {previous_end:g} s y el montaje dura {duration:g} s")
    return scenes


def text_inventory(scenes):
    return {element["id"]: element for scene in scenes for element in scene["text"]}


def check_layout_coverage(scenes, layout):
    """Match measured label groups, native letters and shots to the board regardless of JSON order."""
    inventory = text_inventory(scenes)
    elements = layout.elements if layout is not None else ()
    actual = {}
    labels = [item for item in elements if item.kind != KIND_TEXT and item.letters]
    for item in text_words(elements) + labels:
        if not item.boxes:
            continue
        key = text_block_of(item.id) or item.id
        actual.setdefault(key, []).append(item)
    for key, parts in actual.items():
        entry = inventory.get(key)
        if not entry or not text_visible(entry, COMPLETE):
            raise ValueError(f"clasificá el texto visible {key} del montaje")
        shown = " ".join(part.label for part in sorted(parts, key=lambda part: part.id))
        if _words(shown) != _words(entry["value"]):
            raise ValueError(f"el texto {key} cambió, revisá su función")
    for scene in scenes:
        for element in scene["text"]:
            key = element["id"]
            if key in actual:
                start = min(min(part.boxes) for part in actual[key]) / layout.fps
                if not scene["at"] - 1 / layout.fps <= start < scene["until"]:
                    raise ValueError(f"{key} no comienza en la escena declarada")
            elif key.startswith(("text-", "animated-shot-")) and delivered(element):
                raise ValueError(f"falta en el montaje el texto previsto {key}")
    if layout is None:
        return
    for name, frames in layout.blender.items():
        if frames and not any(scene["at"] <= min(frames) / layout.fps and
                              max(frames) / layout.fps < scene["until"] for scene in scenes):
            raise ValueError(f"alineá el plan con los cuadros reales de la toma {name}")
