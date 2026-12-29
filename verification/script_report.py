"""Turn the independent readings of a script into one short report and say which version prevails."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from script_lint.calibration import calibration_lines  # noqa: E402
from script_lint.contrast import SUPPORTS  # noqa: E402
from script_lint.critique import EXPOSED, OBJECTION, PERSPECTIVES, critique_key, has_countercheck  # noqa: E402
from script_lint.reader_copy import response_key  # noqa: E402
from script_lint.progress import NOTHING, STUCK  # noqa: E402
from script_lint.rubric import APPROVED, BLOCKED, PENDING, WEIGHTS, grade, rubric_id, total  # noqa: E402

DECISIONS = {"priority": "grabarlo primero", "candidate": "listo para grabar", "rewrite": "reescribir el tramo débil",
             "replan": "volver a la idea", "blocked": "hay un problema que impide aprobar",
             "fix": "corregir lo que marca el control",
             PENDING: "falta evidencia o resolver un desacuerdo"}
CRITERIA = {"hook": "Gancho", "idea": "Idea", "promise": "Promesa", "curiosity": "Curiosidad",
            "progression": "Avance", "relevance": "Público", "credibility": "Credibilidad", "interaction": "Interacción"}
CHANGES = {"clue": "una pista", "discard": "un descarte", "recognition": "se reconoce", "data": "un dato",
           "emotion": "una emoción", "decision": "una decisión", "proof": "la prueba", "reading": "tiempo para leer",
           "limit": "un límite", "payoff": "la respuesta", NOTHING: "nada"}
# The reading approved it and the rest of the check did not.
FIX = "fix"
READING_PREFIX = "[critique."
REVIEW_SUFFIX, CHECK_SUFFIX = ".review.json", ".check.json"
# Half a point is about one criterion of weight 15 going up three points. Less than that is a polish.
SUBSTANTIAL = Decimal("0.5")
ROUNDS_BEFORE_REPLAN = 3


class ReportError(ValueError):
    """The report cannot be written with what was provided."""


def _json(path, reason):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ReportError(f"No se pudo leer {path.name}. {reason}") from error


def load(path):
    """Only the check decides. Adding up the scores again would approve what it rejected."""
    if not path.name.endswith(REVIEW_SUFFIX):
        raise ReportError(f"{path.name} tiene que terminar en {REVIEW_SUFFIX}.")
    name = path.name.removesuffix(REVIEW_SUFFIX)
    checked = path.with_name(name + CHECK_SUFFIX)
    review = _json(path, "Revisá la ruta y el formato.")
    result = _json(checked, "Guardá ahí lo que devuelve preproduction.py save con --check y --review.")
    critique = review.get("critique") if isinstance(review, dict) else None
    reading = result.get("reading") if isinstance(result, dict) else None
    if not isinstance(critique, dict) or not isinstance(reading, dict) or "critique" not in reading:
        raise ReportError(f"El control no aceptó la lectura de {name}. Corregí lo que lista {checked.name} y repetilo.")
    if reading.get("rubric") != rubric_id():
        raise ReportError(f"Repetí el control de {name} con la rúbrica vigente antes de comparar.")
    if reading["critique"] != critique_key(critique):
        raise ReportError(f"{path.name} cambió después del control. Repetí el control antes de armar el informe.")
    if not isinstance(critique.get("transfer"), dict):
        raise ReportError(f"Falta la prueba de transferencia (transfer) en {path.name}. Completá la revisión y repetí el control.")
    first = critique.get("first")
    if (not isinstance(first, dict) or not isinstance(first.get("steps"), list)
            or first.get("response") != response_key(first, critique.get("transfer"), critique.get("utility"))):
        raise ReportError(f"Falta la lectura progresiva de {name}. Repetí el control con la lectura completa.")
    if reading["decision"] in APPROVED and (reading.get("blind") is not True
                                           or not has_countercheck(critique["perspectives"]["skeptic"])):
        raise ReportError(f"Falta una lectura a ciegas con contraprueba de {name}. Repetí el control antes de aprobar.")
    scores = {key: grade(critique["scores"][key].get("score")) for key in WEIGHTS}
    errors = [error for error in result.get("errors") or [] if not error.startswith(READING_PREFIX)]
    decision = FIX if errors and reading["decision"] in APPROVED else reading["decision"]
    sidecar = path.with_name(name + ".calibration.json")
    calibration = None
    if sidecar.exists():
        data = _json(sidecar, "Revisá el registro de calibración.")
        try:
            calibration = calibration_lines(data, critique, result)
        except ValueError as error:
            raise ReportError(f"{sidecar.name} · {error}") from error
    return {"calibration": calibration, "name": name, "critique": critique, "scores": scores, "decision": decision, "errors": errors,
            "total": None if None in scores.values() else total(scores)}


def _rank(entry):
    """A version ready to record goes first and a blocked one goes last, whatever their scores."""
    decision = entry["decision"]
    tier = 2 if decision in APPROVED else 0 if decision in (BLOCKED, PENDING) else 1
    return tier, entry["total"] or 0


def prevailing(rounds):
    """The better version stays. A newer one only wins by being better, never by the effort it took."""
    return max(rounds, key=_rank)


def stalled(rounds):
    """Three rewrites in a row that do not clearly beat the best one that could be used."""
    if len(rounds) <= ROUNDS_BEFORE_REPLAN or prevailing(rounds)["decision"] in (*APPROVED, FIX):
        return False
    tier, before = _rank(prevailing(rounds[:-ROUNDS_BEFORE_REPLAN]))
    return all(_rank(entry) < (tier, before + SUBSTANTIAL) for entry in rounds[-ROUNDS_BEFORE_REPLAN:])


def _score(value):
    return "pendiente" if value is None else f"{value.normalize():f}".replace(".", ",")


def write(rounds):
    kept, last = prevailing(rounds), rounds[-1]
    critique = kept["critique"]
    best = critique["best"]
    first = critique["first"]["reactions"][best["at"]]
    lines = [f"**{DECISIONS[kept['decision']].capitalize()}.** Promedio {_score(kept['total'])}.", "",
             f"**Primera impresión de {best['at']}.** {first['understood']} Espera descubrir: {first['expects']}", "",
             "**Por qué**", ""]
    if kept.get("calibration"):
        lines[0] = (f"**Dictamen editorial para {best['at']} · {DECISIONS[kept['decision']]}.** "
                    f"Promedio {_score(kept['total'])}. La calibración no autoriza la grabación.")
    if kept is not last:
        lines[:0] = [f"**Versión actual · {last['name']}.** {DECISIONS[last['decision']].capitalize()}.",
                     f"**Mejor referencia · {kept['name']}**", ""]
    task = critique["utility"]
    lines.extend([f"- Situación · {task['situation']} Sin la herramienta · {task['without']}",
                  f"- En {task['at']} «{task['quote']}» · {task['why']} {task.get('fix', '')}".strip(),
                  f"- En sus palabras · {critique['first']['summary']}"])
    for blocker in critique["blockers"]:
        lines.append(f"- Corrección obligatoria en {blocker['at']} «{blocker['quote']}» · {blocker['why']} → {blocker['fix']}")
    objections = [(name, critique["perspectives"][key]) for key, name in PERSPECTIVES.items()
                  if critique["perspectives"][key].get("verdict") == OBJECTION]
    lines += [f"- {name.capitalize()}: {view['finding']} → {view['fix']}" for name, view in objections] or [
        "- Ninguna de las seis miradas encontró una objeción."]
    skeptic = critique["perspectives"]["skeptic"]
    if "test" in skeptic:
        lines.append(f"- Contraprueba en {skeptic['at']} · {skeptic['test']}")
    for step in critique["first"]["steps"]:
        choice = "seguiría" if step["choice"] == "stay" else "me iría"
        expects = "Nada más." if step["expects"] == NOTHING else step["expects"]
        question = "Sin otra pregunta." if step["question"] == NOTHING else step["question"]
        lines.append(f"- {step['at']} «{step['quote']}» · {step['understood']} Anticipo · {expects} "
                     f"{question} Acá {choice}. {step['why']}")
    transfer = critique["transfer"]
    if "case" in transfer:
        lines.append(f"- Con otro caso · {transfer['case']} → {transfer['answer']}"
                     + (f" No alcanza. {transfer['fix']}" if transfer["verdict"] == STUCK else ""))
    for issue in critique["disagreements"]:
        positions = " / ".join(f"{side['by']} · {side['position']}" for side in issue["between"])
        settled = f"{issue['resolution']} Se comprobó en {issue['at']} «{issue['quote']}»." if issue.get("resolution") else "Sin resolver"
        lines.append(f"- {issue['about']} · {positions} → {settled}")
    lines += [f"- El control marca: {error}" for error in kept["errors"]]
    lines += [f"- {'Error comprobado' if 'fact' in entry else 'Impide aprobar'} en {entry['at']} «{entry['quote']}»: "
              f"{entry['why']} → {entry['fix']}" for entry in critique["blockers"]]
    lines += [f"- La prueba de {entry['at']} «{entry['quote']}» no cierra. Demuestra que {entry['concludes']} Falta: "
              f"{entry['missing']}" for entry in critique["contrast"] if entry["verdict"] != SUPPORTS]
    lines += [f"- {reader['by']} ya conocía parte del guion: {reader['saw']}" for reader in critique["readers"]
              if reader["context"] == EXPOSED]
    lines += ["", "| Tramo | Qué cambia | Qué se sigue preguntando | Si se saca |", "| --- | --- | --- | --- |"]
    lines += [f"| {entry['at']} · «{entry['quote']}» | {CHANGES[entry['change']]} | "
              f"{'nada' if entry['question'] == NOTHING else entry['question']} | "
              f"{entry['fix'] if entry['change'] == NOTHING else entry['lost']} |" for entry in critique["map"]]
    lines += [f"- En {entry['at']} «{entry['quote']}» → {entry['fix']}" for entry in critique["map"]
              if entry["change"] != NOTHING and entry.get("fix")]
    lines += ["", "| Criterio | Nota | Por qué |", "| --- | ---: | --- |"]
    lines += [f"| {CRITERIA[key]} | {_score(kept['scores'][key])} | "
              f"{critique['scores'][key].get('why') or critique['scores'][key]['pending']} |" for key in WEIGHTS]
    risk = critique["risk"]
    lines += ["", f"**Mejor gancho.** {best['at']}. {best['why']}", "", f"**Propuesta.** {critique['proposal']}", ""]
    if risk.get("none"):
        lines.append(f"**Hipótesis.** Sin un punto de abandono claro. {risk['none']}")
    else:
        label = "Hipótesis sin medir"
        if risk.get("basis") == "measured":
            lines.append(f"**Fuente de la medición.** {risk['source']}")
            label = "Explicación por comprobar"
        lines.append(f"**{label}.** En {risk['at']} «{risk['quote']}» se iría porque {risk['why']} Cambio: {risk['fix']} "
                     f"Efecto esperado: {risk['effect']}")
    if len(rounds) > 1:
        lines += ["", "**Versiones**", ""]
        lines += [f"- {entry['name']}: {_score(entry['total'])}, {DECISIONS[entry['decision']]}"
                  f"{' ← queda esta' if entry is kept else ''}" for entry in rounds]
        if kept is not last:
            lines += ["", "La última versión no supera a la anterior. Conservá la que ya estaba."]
        if stalled(rounds):
            lines += ["", f"Van {ROUNDS_BEFORE_REPLAN} vueltas sin una mejora clara. Cambiá el enfoque o la idea en vez de "
                          "seguir puliendo frases. El esfuerzo no sube la nota."]
    for entry in rounds:
        if entry.get("calibration"):
            lines += ["", f"## Calibración de {entry['name']}", "", *entry["calibration"]]
    return "\n".join(lines) + "\n"


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Informe breve de la lectura independiente de un guion.")
    parser.add_argument("reviews", type=Path, nargs="+", help="las revisiones, de la primera versión a la última. Al lado va su .check.json")
    options = parser.parse_args(arguments)
    try:
        print(write([load(path) for path in options.reviews]), end="")
    except ReportError as error:
        print(f"✗ script_report: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
