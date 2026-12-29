"""Turn the independent readings of a script into one short report and say which version prevails."""
import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from script_lint.critique import OBJECTION, PERSPECTIVES  # noqa: E402
from script_lint.rubric import APPROVED, PENDING, WEIGHTS, decide, grade, total  # noqa: E402

DECISIONS = {"priority": "grabarlo primero", "candidate": "listo para grabar", "rewrite": "reescribir el tramo débil",
             "replan": "volver a la idea", "blocked": "hay un problema que impide aprobar",
             PENDING: "falta evidencia o resolver un desacuerdo"}
CRITERIA = {"hook": "Gancho", "idea": "Idea", "promise": "Promesa", "curiosity": "Curiosidad",
            "progression": "Avance", "relevance": "Público", "credibility": "Credibilidad", "interaction": "Interacción"}
# Half a point is about one criterion of weight 15 going up three points. Less than that is a polish.
SUBSTANTIAL = 0.5
ROUNDS_BEFORE_REPLAN = 3


class ReportError(ValueError):
    """The report cannot be written with what was provided."""


def load(path):
    try:
        critique = json.loads(path.read_text(encoding="utf-8")).get("critique")
        scores = {key: grade(critique["scores"][key].get("score")) for key in WEIGHTS}
        complete = all(isinstance(critique[key], kind) for key, kind in (
            ("perspectives", dict), ("map", list), ("risk", dict), ("action", dict), ("best", dict), ("proposal", str),
            ("first", dict), ("blockers", list)))
    except (AttributeError, KeyError, TypeError, ValueError):
        complete = False
    if not complete:
        raise ReportError(f"{path.name} no tiene una lectura independiente completa en «critique».")
    unresolved = any(not entry.get("resolution") for entry in critique.get("disagreements", []))
    decision = decide(scores, bool(critique["blockers"]))
    if unresolved and decision in APPROVED:
        decision = PENDING
    return {"name": path.name, "critique": critique, "scores": scores, "decision": decision,
            "total": None if None in scores.values() else total(scores)}


def prevailing(rounds):
    """The better version stays. A newer one only wins by being better, never by the effort it took."""
    def rank(entry):
        return entry["decision"] != "blocked" and entry["decision"] != PENDING, entry["total"] or 0
    best = rounds[0]
    for entry in rounds[1:]:
        if rank(entry) > rank(best):
            best = entry
    return best


def stalled(rounds):
    """Three rewrites in a row that do not clearly beat what was there before."""
    if len(rounds) <= ROUNDS_BEFORE_REPLAN:
        return False
    before = max((entry["total"] or 0) for entry in rounds[:-ROUNDS_BEFORE_REPLAN])
    return all((entry["total"] or 0) - before < SUBSTANTIAL for entry in rounds[-ROUNDS_BEFORE_REPLAN:])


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
    objections = [(name, critique["perspectives"][key]) for key, name in PERSPECTIVES.items()
                  if critique["perspectives"][key].get("verdict") == OBJECTION]
    lines += [f"- {name.capitalize()}: {view['finding']} → {view['fix']}" for name, view in objections] or [
        "- Ninguna de las seis miradas encontró una objeción."]
    lines += [f"- Impide aprobar: {entry['why']} → {entry['fix']}" for entry in critique["blockers"]]
    lines += ["", "| Tramo | Qué cambia | Si se saca |", "| --- | --- | --- |"]
    lines += [f"| {entry['at']} · «{entry['quote']}» | {'nada' if entry['change'] == 'none' else entry['change']} | "
              f"{entry.get('lost') or entry.get('fix')} |" for entry in critique["map"]]
    lines += ["", "| Criterio | Nota |", "| --- | ---: |"]
    lines += [f"| {CRITERIA[key]} | {_score(kept['scores'][key])} |" for key in WEIGHTS]
    risk = critique["risk"]
    lines += ["", f"**Mejor gancho.** {best['at']}. {best['why']}", "", f"**Propuesta.** {critique['proposal']}", ""]
    if risk.get("none"):
        lines.append(f"**Hipótesis.** Sin un punto de abandono claro. {risk['none']}")
    else:
        label = "Dato medido" if risk.get("basis") == "measured" else "Hipótesis sin medir"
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
    return "\n".join(lines) + "\n"


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Informe breve de la lectura independiente de un guion.")
    parser.add_argument("reviews", type=Path, nargs="+", help="las revisiones, de la primera versión a la última")
    options = parser.parse_args(arguments)
    try:
        print(write([load(path) for path in options.reviews]), end="")
    except (OSError, ReportError) as error:
        print(f"✗ script_report: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
