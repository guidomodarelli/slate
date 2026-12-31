"""Check the second reading of a script. It must come from someone other than its author."""
import hashlib
import json
import re

from .contrast import check_contrast
from .evidence import explained, meaningful
from .observations import first_impressions, observations
from .progress import check_application, check_progress, complete_step, request_only
from .reader_copy import passages, reading_version, response_key
from .rubric import APPROVED, PENDING, REPLAN, REWRITE, WEIGHTS, decide, grade, rubric_id, total, valid_weights
from .timeline import OPENING, clean

PERSPECTIVES = {
    "viewer": "espectador indiferente", "hooks": "ganchos", "desire": "promesa y deseo",
    "retention": "retención", "interaction": "interacción", "skeptic": "crítica escéptica",
}
CLEAR, OBJECTION = "clear", "objection"
CLEAN, EXPOSED = "clean", "exposed"
IMPRESSIONS = ("understood", "expects", "leave", "secondLine")
SECONDS = ("1", "3", "6")
NEEDS_IMAGE = "needsImage"
# Reloop turns a new script without a status into «por grabar», so only this one can wait for a reading.
IN_REVIEW = "en revisión"
VERSION = re.compile(r"G([1-9]\d*)")


def complete_reaction(reaction):
    """What was understood at each moment, before anyone explained the opening."""
    seconds = reaction.get("seconds") if isinstance(reaction, dict) else None
    return (isinstance(seconds, dict) and all(meaningful(seconds.get(moment)) for moment in SECONDS)
            and all(explained(reaction.get(key)) for key in IMPRESSIONS)
            and (NEEDS_IMAGE not in reaction or explained(reaction[NEEDS_IMAGE])))


def visible_actions(opening):
    """The pictures the audience would see. Framing and notes are for whoever records."""
    return [shot["accion"] for shot in opening.get("tomas") or [] if isinstance(shot, dict) and shot.get("accion")]


def openings_key(openings):
    """Identify the words, card and pictures a reader reacted to, regardless of emphasis or spacing."""
    shown = [[clean(opening.get("dice")), clean(opening.get("placa")), *map(clean, visible_actions(opening))]
             for opening in openings]
    return hashlib.sha256(json.dumps(shown, ensure_ascii=False).encode()).hexdigest()


def located(timelines, point, *, review_alternates=False):
    """Find literal evidence. «G2» names the second opening, the other sections are shared."""
    if not isinstance(point, dict) or not isinstance(point.get("at"), str):
        return None
    version = VERSION.fullmatch(point["at"])
    if version:
        index = int(version[1]) - 1
        if index >= len(timelines):
            return None
        found = timelines[index].locate({**point, "at": OPENING})
    else:
        found = None if point["at"] == OPENING else timelines[0].locate(point, review_alternates=review_alternates)
    return found if found and any(character.isalnum() for character in found.quote) else None


def located_for_review(timelines, point):
    """Include unselected options when locating an editorial finding."""
    return located(timelines, point, review_alternates=True)


def same_context(first, reply):
    """A later disclosure must never disappear when a reading is saved."""
    return all(key not in reply or (key in first and reply[key] == first[key]) for key in ("context", "saw"))


def valid_exposure(reader):
    return ((reader.get("context") == CLEAN and "saw" not in reader)
            or (reader.get("context") == EXPOSED and explained(reader.get("saw"))))


def _readers(critique, reject):
    """The author's name can never be on the list of readers."""
    author = clean(critique.get("author"))
    if not meaningful(critique.get("author")):
        reject("author", "Indicá quién escribió el guion para comprobar que lo lee otra persona o agente.")
    readers = {}
    for reader in critique.get("readers") if isinstance(critique.get("readers"), list) else []:
        name = clean(reader.get("by")) if isinstance(reader, dict) else ""
        if not meaningful(name):
            reject("readers", "Identificá a cada persona o agente que leyó el guion.")
            continue
        if name == author:
            reject("alone", "Quien escribió el guion no puede aprobarlo. Pedí la lectura a otra persona o agente.")
            continue
        if reader.get("context") not in (CLEAN, EXPOSED):
            reject("context", "Indicá si la primera lectura fue sin contexto (clean) o si ya conocía algo (exposed).")
        elif reader["context"] == CLEAN and not valid_exposure(reader):
            reject("context", "Si ya viste una pista, registrá la lectura como exposed y repetila con alguien sin contexto.")
        elif not valid_exposure(reader):
            reject("context", "Explicá en saw qué conocía antes de leer. Si se puede, repetí con alguien sin contexto.")
        if name in readers:
            reject("readers", f"{reader['by']} figura dos veces. Dejá una sola entrada con lo que ya conocía.")
            continue
        readers[name] = reader
    if not readers:
        reject("readers", "Falta una lectura de alguien que no haya escrito el guion.")
    return readers


def check_first_reading(first, openings, readers, reject):
    """The reaction was fixed before the rest of the script and stays available next to the final decision."""
    if not isinstance(first, dict):
        reject("first", "Falta la primera reacción. Prepará la lectura con verification/read_script.py.")
        return
    if first.get("openings") != openings_key(openings):
        reject("first", "La primera reacción corresponde a otras aperturas. Repetí la lectura con las actuales.")
        return
    if clean(first.get("by")) not in readers:
        reject("first", "La primera reacción tiene que ser de una de las personas o agentes que leyeron el guion.")
    shown = first["shown"] if isinstance(first.get("shown"), list) else []
    if sorted(map(str, shown)) != [
            f"G{number}" for number in range(1, len(openings) + 1)]:
        reject("first", "Falta en shown el orden en que se leyeron las aperturas. Copiá completo lo que devuelve reveal.")
    reactions = first.get("reactions")
    for number in range(1, len(openings) + 1):
        reaction = reactions.get(f"G{number}") if isinstance(reactions, dict) else None
        if isinstance(reaction, dict) and not same_context(first, reaction):
            reject("context", "Cambió el contexto de la reacción. Repetí la lectura con otra persona.")
        if not complete_reaction(reaction):
            reject("first", f"En G{number} falta qué se entendió al segundo, a los tres y a los seis, qué se espera "
                            "descubrir, por qué alguien se iría o si mejora empezando por la segunda frase.")


def has_countercheck(view):
    """Reject a restatement of the claim, even if only the punctuation changed."""
    def words(value):
        return re.findall(r"\w+", clean(value))

    test = view.get("test")
    return explained(test) and all(words(test) != words(view.get(key)) for key in ("finding", "quote"))


def _perspectives(critique, timelines, readers, reject):
    """Ask for six readings. «No objection» is a valid result, a made-up one is not."""
    views = critique.get("perspectives")
    findings = {}
    for key, name in PERSPECTIVES.items():
        view = views.get(key) if isinstance(views, dict) else None
        if not isinstance(view, dict):
            reject(key, f"Falta la mirada de {name}.")
            continue
        if clean(view.get("by")) not in readers:
            reject(key, f"La mirada de {name} necesita un responsable que haya leído el guion y no lo haya escrito.")
        if not located(timelines, view, review_alternates=view.get("verdict") == OBJECTION):
            reject(key, f"Citá la frase, placa o toma que sostiene la mirada de {name}.")
        if not explained(view.get("finding")):
            reject(key, f"Contá qué se observó en la mirada de {name}.")
        finding = clean(view.get("finding"))
        if key == "skeptic" and not has_countercheck(view):
            reject(key, "Indicá en test qué comprobaste y qué pasó, sin repetir la cita ni la conclusión.")
        if finding and finding in findings:
            reject(key, f"La mirada de {name} repite la de {findings[finding]}. Observá algo propio o indicá que no hay objeción.")
        findings.setdefault(finding, name)
        if view.get("verdict") not in (CLEAR, OBJECTION):
            reject(key, "Elegí clear si no encontraste un problema u objection si hay algo para corregir.")
        elif view["verdict"] == OBJECTION and not all(explained(view.get(key)) for key in ("fix", "effect")):
            reject(key, "Una objeción necesita en effect la consecuencia para quien mira y en fix un cambio concreto. "
                        "Si no hay problema, usá clear.")


def _disagreements(critique, timelines, readers, reject):
    """Keep both positions and the passage that settled them. How many agreed is not a passage."""
    entries = critique.get("disagreements")
    if not isinstance(entries, list):
        reject("disagreements", "Registrá los desacuerdos en una lista. Si no hubo, dejala vacía.")
        return False
    unresolved = False
    for entry in entries:
        between = entry.get("between") if isinstance(entry, dict) else None
        if (not isinstance(between, list) or len(between) < 2 or not explained(entry.get("about"))
                or not all(isinstance(side, dict) and clean(side.get("by")) in {*readers, clean(critique.get("author"))}
                           and explained(side.get("position")) for side in between)
                or len({clean(side["by"]) for side in between}) < 2):
            reject("disagreements", "Por cada desacuerdo indicá el tema y qué sostuvo cada parte. Tienen que ser dos distintas.")
        elif not explained(entry.get("resolution")):
            unresolved = True
        elif not located(timelines, entry):
            reject("disagreements", "Citá la frase, placa o toma de la versión elegida que resolvió el desacuerdo.")
    return unresolved


def _scores(critique, timelines, reject):
    """A criterion without evidence stays pending. Nobody fills it in with an invented number."""
    entries = critique.get("scores")
    scores = {}
    for key in WEIGHTS:
        entry = entries.get(key) if isinstance(entries, dict) else None
        scores[key] = None
        if not isinstance(entry, dict):
            reject(f"score.{key}", "Falta la nota o el motivo por el que queda pendiente.")
        elif "pending" in entry:
            if "score" in entry or not explained(entry["pending"]):
                reject(f"score.{key}", "Si falta evidencia, explicá cuál en pending y no pongas nota.")
        elif grade(entry.get("score")) is None:
            reject(f"score.{key}", "La nota va de 0 a 10.")
        elif not located(timelines, entry) or not explained(entry.get("why")):
            reject(f"score.{key}", "Citá en el guion qué sostiene la nota y explicá por qué.")
        elif key == "interaction" and grade(entry["score"]) > 0 and request_only(entry):
            reject("score.interaction", "Citá un motivo para interactuar, además del pedido. Si falta evidencia, usá pending.")
        else:
            scores[key] = grade(entry["score"])
    return scores


def _best(critique, openings, reject):
    best = critique.get("best")
    version = VERSION.fullmatch(best["at"]) if isinstance(best, dict) and isinstance(best.get("at"), str) else None
    if not version or int(version[1]) > len(openings) or not explained(best.get("why")):
        reject("best", "Elegí la mejor apertura (G1, G2 o G3) y por qué les gana a las otras.")
    if not explained(critique.get("proposal")):
        reject("proposal", "Proponé el cambio que más mejoraría el guion o explicá por qué lo dejarías igual.")


def _unseen(critique, timelines):
    """Openings that depend on a picture nobody contrasted. Their words alone cannot discard them."""
    entries = critique.get("storyboard")
    seen = {entry["at"] for entry in (entries if isinstance(entries, list) else [])
            if located(timelines, entry) and entry.get("field") == "shot" and explained(entry.get("finding"))}
    reactions = critique["first"]["reactions"]
    return [at for at in (f"G{number}" for number in range(1, len(timelines) + 1))
            if NEEDS_IMAGE in reactions[at] and at not in seen]


def critique_key(critique):
    """Tie a decision to the exact reading it came from."""
    return hashlib.sha256(json.dumps(critique, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _blockers(critique, timelines, reject):
    entries = critique.get("blockers")
    if not isinstance(entries, list):
        reject("blockers", "Listá los problemas que impiden aprobar. Si no hay, dejá la lista vacía.")
        return True
    for entry in entries:
        if (not located_for_review(timelines, entry) or not explained(entry.get("why")) or not explained(entry.get("fix"))):
            reject("blockers", "Citá el problema que impide aprobar, qué observaste en why y qué lo resolvería en fix.")
        elif not explained(entry.get("effect")):
            reject("blockers", "Explicá en effect qué consecuencia tiene el problema para quien mira.")
        elif "fact" in entry and not explained(entry["fact"]):
            reject("blockers", "En fact contá con qué dato o material se comprueba el error. Si es tu opinión, sacalo.")
    return bool(entries)


def check_critique(script, openings, timelines, review, report):
    """Report the decision of the second reading. Without one, a script remains a proposal."""
    critique = review.get("critique")
    ready = clean(script.get("estado")) != IN_REVIEW
    reading = report["reading"] = {"decision": PENDING, "score": None, "approved": False}
    if not valid_weights():
        report["errors"].append("[critique.weights] Revisá verification/script_lint/rubric.py. "
                                "Los pesos deben ser enteros entre 0 y 100 y sumar 100.")
        return

    def pending(code, reason):
        report["errors" if ready else "warnings"].append(f"[critique.{code}] {reason}")

    if critique is None:
        pending("missing", "Falta la lectura de alguien que no escribió el guion. Guardalo «en revisión» y seguí "
                           "skill-rules/revisor-guion.md antes de darlo por aprobado.")
        return
    if not isinstance(critique, dict):
        report["errors"].append("[critique.format] La lectura independiente tiene que ser un objeto.")
        return
    if critique.get("fingerprint") != report["fingerprint"]:
        pending("stale", "La lectura independiente es de otra versión y no aprueba esta. Pedí que la revisen de nuevo.")
        return
    problems = []

    def reject(code, reason):
        problems.append(f"[critique.{code}] {reason}")

    readers = _readers(critique, reject)
    check_first_reading(critique.get("first"), openings, readers, reject)
    first = critique.get("first")
    if isinstance(first, dict) and (first.get("medium") != "script" or first.get("version") != reading_version(script, openings)):
        reject("first", "La reacción no identifica este guion completo. Repetí la lectura sobre la versión actual.")
    if isinstance(first, dict):
        reader = readers.get(clean(first.get("by")), {})
        if not valid_exposure(first) or (first["context"] == EXPOSED and reader.get("saw") != first["saw"]):
            reject("context", "Conservá quién leyó y qué conocía al empezar la lectura.")
        steps = first.get("steps")
        expected = list(passages(script))
        if (not isinstance(steps, list) or len(steps) != len(expected)
                or not all(complete_step(step, at, sample) and same_context(first, step)
                           for step, (at, sample) in zip(steps, expected))):
            reject("steps", "Falta una reacción al texto mostrado o no respeta el orden de los tramos.")
        if first.get("response") != response_key(first, critique.get("transfer"), critique.get("utility")):
            reject("first", "Copiá first, transfer y utility completos de la misma lectura.")
    _perspectives(critique, timelines, readers, reject)
    unresolved = _disagreements(critique, timelines, readers, reject)
    scores = _scores(critique, timelines, reject)
    blocked = _blockers(critique, timelines, reject)
    insufficient, unclear = check_contrast(critique, review, readers, reject)
    _best(critique, openings, reject)
    idle = check_progress(critique, timelines, located_for_review, report, reject)
    stuck = check_application({**critique, "summary": first.get("summary") if isinstance(first, dict) else None},
                              script["intencion"], timelines, located, reject)
    if problems:
        report["errors"].extend(problems)
        return
    for passage in insufficient:
        pending("contrast", f"La cita es correcta y no alcanza para lo que se promete. {passage}")
    for passage in unclear:
        pending("contrast", f"Queda una duda sobre la prueba. {passage}")
    decision = decide(scores, blocked or bool(insufficient))
    utility = critique["utility"]["verdict"]
    if utility == "replan" and decision in (*APPROVED, REWRITE):
        decision = REPLAN
    if (stuck or idle or utility == "remove") and decision in APPROVED:
        decision = REWRITE
    first_reader = readers[clean(critique["first"]["by"])]
    reading["blind"] = first_reader["context"] == CLEAN
    if (unresolved or unclear or not reading["blind"]) and decision in APPROVED:
        decision = PENDING
    unseen = _unseen(critique, timelines)
    if unseen and decision in (REPLAN, REWRITE):
        pending("storyboard", f"El interés de {', '.join(unseen)} depende de lo que se ve. Contrastá cada una con sus "
                              "imágenes y citá su toma en «storyboard» antes de descartar la idea.")
        decision = PENDING
    elif discarded := [at for at in unseen if at != critique["best"]["at"]]:
        report["warnings"].append(f"[critique.storyboard] {', '.join(discarded)} quedó atrás solo por sus palabras y depende "
                                  "de lo que se ve. Citá su toma en «storyboard» si querés descartarla con la imagen.")
    reading["critique"] = critique_key(critique)
    reading["decision"] = decision
    reading["score"] = None if None in scores.values() else str(total(scores))
    reading["rubric"] = rubric_id()
    reading["approved"] = decision in APPROVED
    reading["pendingScores"] = [key for key in WEIGHTS if scores[key] is None]
    reading["observations"] = observations(critique, OBJECTION, timelines, located_for_review)
    reading["firstImpressions"] = first_impressions(critique)
    for reader in readers.values():
        if reader["context"] == EXPOSED:
            report["warnings"].append(f"[critique.context] {reader['by']} ya conocía parte del guion. Su primera "
                                      f"reacción no fue a ciegas. {reader['saw']} Para aprobar hace falta una primera lectura limpia.")
    if not reading["approved"]:
        pending("decision", {
            "blocked": "Hay un problema que impide aprobar aunque el promedio sea alto. Corregilo y pedí otra lectura.",
            "replan": "La idea no alcanza. Volvé a elegir qué le aporta a quien mira antes de reescribir frases.",
            "rewrite": "La idea sirve y el texto todavía no. Corregí el tramo más débil y pedí otra lectura.",
            PENDING: "Falta evidencia o resolver un desacuerdo. Completalo antes de decidir.",
        }[decision])
