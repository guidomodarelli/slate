"""Translate spoken concepts into optional illustration beats. Approved inserts always own their time."""
from dataclasses import dataclass
from math import ceil

from editorial.anchors import UNCERTAIN, phrases
from editorial.plan import render_preferences
from pixel_audio import gesture
from pixel_props import PROPS
from constants import FRAMES_PER_SECOND
from pixel_stage import POP_SECONDS, PixelStageScene, StageActor
from reel_contracts import KINETIC_SOUND_GAP_SECONDS
from scenes import TalkingScene
from thresholds import MIN_GRAPHIC_SECONDS
from transcript import normalize

STAGE_SECONDS = 1.8
MIN_STAGE_SECONDS = MIN_GRAPHIC_SECONDS + .25
BREATHING_ROOM = .8
LAST_HOLD = .6
CENTER = (500, 675)
MAX_ART_SIZE = 550
CUE_MOTIF = {"warning": "problem", "result": "verification", "action": "entrance", "focus": "discovery"}
AMBIGUOUS = {normalize(term) for term in UNCERTAIN}


@dataclass(frozen=True)
class Concept:
    words: str
    artwork: tuple
    motif: str


CONCEPTS = {
    "money": Concept("plata dinero pesos dolares billetera efectivo presupuesto ahorro ahorros costo precio sueldo",
                     ("wallet_cash",), "entrance"),
    "payment": Concept("pagar paga pagas pago pagos pague pagando abonar gastar gastas gasto gastos",
                       ("wallet_cash", "wallet"), "entrance"),
    "income": Concept("cobrar cobras cobro ingresos ganar ganaste", ("wallet", "wallet_cash"), "discovery"),
    "time": Concept("tiempo minuto minutos hora horas reloj plazo plazos segundos demora", ("alarm_clock",), "air"),
    "work": Concept("trabajo trabajar tareas tarea oficina empleo laburo", ("briefcase", "gear"), "entrance"),
    "client": Concept("cliente", ("client",), "entrance"),
    "clients": Concept("clientes fila", ("client", "queue"), "entrance"),
    "documents": Concept("documento documentos archivo archivos informe informes papeles", ("folder", "report"), "air"),
    "paperwork": Concept("acta actas multa multas reclamo reclamos escrito escritos descargo descargos",
                         ("folder", "contract_blank"), "air"),
    "research": Concept("ley leyes normativa bibliografia fuente-oficial", ("book", "magnifier"), "discovery"),
    "pdf": Concept("pdf", ("pdf_file",), "air"),
    "ai": Concept("ia i.a inteligencia-artificial", ("processor", "processor_active"), "discovery"),
    "problem": Concept("error errores problema problemas falla fallo riesgo peligro dificultades", ("warning",), "problem"),
    "outcome": Concept("resultado resultados", ("report",), "discovery"),
    "result": Concept("resuelto verificado aprobada aprobado correcto exito solucion logrado",
                      ("report", "report_checked"), "verification"),
    "worry": Concept("preocupado preocupada miedo estres angustia nervioso nerviosa", ("worried",), "problem"),
    "relief": Concept("alivio felicidad feliz alegria tranquilo tranquila emocion emocionado emocionada", ("relieved",), "closing"),
}
LOOKUP = {term: key for key, concept in CONCEPTS.items() for term in concept.words.split()}


class ConceptStage(PixelStageScene):
    """A single readable subject. Its animation is bounded independently of the speaker and captions."""

    check_artwork = True

    def __init__(self, key, start, end):
        self.concept = key
        artwork = CONCEPTS[key].artwork
        size = max(max(PROPS[name].cells) for name in artwork)
        changes = ((start + (end-start)*.38, artwork[1]),) if len(artwork) > 1 else ()
        actor = StageActor(artwork[0], ((start, CENTER),), start, pixel_size=MAX_ART_SIZE//size,
                           leave=end-POP_SECONDS-1/FRAMES_PER_SECOND, changes=changes)
        super().__init__(start, end, [actor])


def _ideas(words, cues, hook_end):
    tokens = [normalize(word["word"].strip("*")) for word in words]
    for group in phrases(words):
        if any(cues.get(index) == "rest" for index in group):
            continue
        uncertain = any(tokens[index] in AMBIGUOUS or "?" in words[index]["word"] or "¿" in words[index]["word"]
                        for index in group)
        for index in sorted(group, key=lambda position: position not in cues):
            if words[index]["start"] < hook_end:
                continue
            term = tokens[index]
            if term == "inteligencia" and index+1 < group.stop and tokens[index+1] == "artificial":
                term = "inteligencia-artificial"
            if term == "fuente" and index+1 < group.stop and tokens[index+1] == "oficial":
                term = "fuente-oficial"
            key = LOOKUP.get(term)
            if key in {"income", "payment", "money"}:
                nearby = {LOOKUP.get(tokens[position]) for position in group if abs(position-index) <= 3}
                if uncertain or {"payment", "income"} <= nearby:
                    key = "money"
                elif "payment" in nearby:
                    key = "payment"
                elif "income" in nearby and "money" in nearby:
                    key = "income"
                elif term in {"ganar", "ganaste"}:
                    continue
            if key is None or (uncertain and key in {"problem", "result", "worry", "relief"}):
                continue
            if ((key == "result" and cues.get(index) == "warning")
                    or (key == "problem" and cues.get(index) == "result")):
                continue
            yield group.start, index, key


def _overlaps(start, end, intervals):
    return any(start < right and left < end for left, right in intervals)


def _reserve_stage(scenes, key, start, end):
    for index, scene in enumerate(scenes):
        if isinstance(scene, TalkingScene) and scene.start <= start < end <= scene.end:
            stage = ConceptStage(key, start, end)
            replacement = [stage]
            if scene.start < start:
                replacement.insert(0, TalkingScene(scene.start, start, scene.timeline))
            if scene.end > end:
                replacement.append(TalkingScene(end, scene.end, scene.timeline))
            scenes[index:index+1] = replacement
            return stage
    return None


def direct(job, words, events, scenes, icons, duration, hook_end, seconds_per_accent):
    """Mutate the new plan only. No illustration is required when there is no supported spoken concept."""
    editorial = job["editorial"]
    cues = {cue["word_index"]: cue["intent"] for cue in editorial.get("cues", ())}
    protected = [(item["start"], item["end"]) for item in job.get("b_roll", ())]
    protected.extend((icon.start, icon.end) for icon in icons)
    rests = [(words[group.start]["start"], words[group.stop-1]["end"]) for group in phrases(words)
             if group and any(cues.get(index) == "rest" for index in group)]
    candidates = []
    shown = set()
    assigned = set()
    for phrase_start, index, key in _ideas(words, cues, hook_end):
        if phrase_start in assigned:
            continue
        start = words[index]["start"]
        next_rest = min((left for left, _ in rests if left >= start), default=duration)
        end = min(start + STAGE_SECONDS, duration - LAST_HOLD, next_rest)
        if end-start < MIN_STAGE_SECONDS or key in shown:
            continue
        if _overlaps(start-BREATHING_ROOM, end+BREATHING_ROOM, protected):
            continue
        stage = _reserve_stage(scenes, key, start, end)
        if stage:
            protected.append((start, end))
            assigned.add(phrase_start)
            shown.add(key)
            candidates.append((1, start, CUE_MOTIF.get(cues.get(index), CONCEPTS[key].motif)))
    for item in job.get("b_roll", ()):
        candidates.append((1, item["start"], "air"))
    for event in events:
        if event["layer"] != "sfx":
            continue
        index = event["word_index"]
        intent = cues.get(index)
        motif = CUE_MOTIF.get(intent, {"impact": "problem", "pop": "verification",
                                       "whoosh": "air"}.get(event["kind"], "entrance"))
        if (intent == "action" or event["kind"] == "whoosh") and event["start"] > duration - 3:
            motif = "closing"
        candidates.append((0 if intent else 2, event["start"], motif))
    gap = max(KINETIC_SOUND_GAP_SECONDS, render_preferences(job).get("gap", 0))
    limit = ceil(duration / seconds_per_accent)
    selected = []
    has_accent = False
    for _, time, motif in sorted(candidates):
        if len(selected) >= limit:
            break
        if _overlaps(time, time + .2, rests) or not 0 <= time < duration:
            continue
        if all(round(abs(sound.time-time), 8) >= gap for sound in selected):
            accent = not has_accent and motif in {"problem", "verification", "discovery"}
            selected.append(gesture(time, motif, accent=accent))
            has_accent |= accent
    return sorted(selected, key=lambda event: event.time)
