"""Give a reader one opening at a time, and the rest of the script only after recording every reaction."""
import argparse
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from script_lint.contrast import evidence_points  # noqa: E402
from script_lint.critique import (IMPRESSIONS, NEEDS_IMAGE, SECONDS, complete_reaction, openings_key,
                                  visible_actions)  # noqa: E402
from script_lint.evidence import meaningful  # noqa: E402

ORDER = "order.json"
LABELS = "ABCDEFGHIJ"
KEPT = ("by", "seconds", *IMPRESSIONS, NEEDS_IMAGE)
# Reading pace of a short vertical video. It only decides how many words fit in each moment.
WORDS_PER_SECOND = 2.5


class ReadingError(ValueError):
    """The reading cannot continue without losing or biasing the first reaction."""


def _opening(value):
    return {"dice": value} if isinstance(value, str) else value


def openings_of(script):
    """Return the main opening and its alternatives as the kit's script file stores them."""
    openings = [_opening(value) for value in [script.get("gancho"), *(script.get("ganchos_extra") or [])]]
    if not all(isinstance(opening, dict) and isinstance(opening.get("dice"), str) for opening in openings):
        raise ReadingError("El guion necesita un gancho con texto y alternativas del mismo formato.")
    if len(openings) > len(LABELS):
        raise ReadingError(f"Se pueden comparar hasta {len(LABELS)} aperturas por lectura.")
    return openings


def _visible(opening):
    """Leave out the angle, the notes and anything the audience would not see or hear."""
    words = opening["dice"].split()
    shown = {f"voz a los {second} s": " ".join(words[:round(int(second) * WORDS_PER_SECOND)]) for second in SECONDS}
    shown["dice"] = opening["dice"]
    if opening.get("placa"):
        shown["placa"] = opening["placa"]
    actions = visible_actions(opening)
    return {**shown, "imagen": actions} if actions else shown


def _write_once(path, data):
    try:
        with path.open("x", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
    except FileExistsError:
        raise ReadingError(f"Ya existe {path.name}. La primera reacción no se reemplaza. Usá otra carpeta para una "
                           "lectura nueva.") from None


def _load(path, reason):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReadingError(reason) from None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise ReadingError(f"{path.name} está dañado. Empezá otra lectura en una carpeta nueva.")
    return data


def _order(script, folder):
    """Return which opening each label stands for, only while the openings remain the same."""
    order = _load(folder / ORDER, "Primero mostrá las aperturas con start.")
    openings = openings_of(script)
    if order.get("openings") != openings_key(openings):
        raise ReadingError("Las aperturas cambiaron desde que empezó esta lectura. Empezá otra en una carpeta nueva.")
    labels = order.get("labels")
    versions = {f"G{number}" for number in range(1, len(openings) + 1)}
    if not isinstance(labels, dict) or set(map(str, labels.values())) != versions or len(labels) != len(versions):
        raise ReadingError(f"{ORDER} está dañado. Empezá otra lectura en una carpeta nueva.")
    return labels


def _pending(labels, folder):
    return [label for label in labels if not (folder / f"{label}.json").exists()]


def _show(script, labels, label):
    return {"apertura": label, "faltan": list(labels)[list(labels).index(label) + 1:],
            "muestra": _visible(openings_of(script)[int(labels[label][1:]) - 1])}


def start(script, folder):
    """Show the first opening. The order is random and the labels say nothing about the author's favorite."""
    openings = openings_of(script)
    order = random.sample(range(1, len(openings) + 1), len(openings))
    folder.mkdir(parents=True, exist_ok=True)
    labels = {LABELS[place]: f"G{number}" for place, number in enumerate(order)}
    _write_once(folder / ORDER, {"openings": openings_key(openings), "labels": labels})
    return _show(script, labels, LABELS[0])


def react(script, folder, reaction):
    """Record the reaction to the current opening and only then show the next one."""
    labels = _order(script, folder)
    pending = _pending(labels, folder)
    if not pending:
        raise ReadingError("Ya están todas las reacciones y no se reemplazan. Seguí con reveal.")
    label = pending[0]
    if not isinstance(reaction, dict) or not meaningful(reaction.get("by")) or not complete_reaction(reaction):
        raise ReadingError(f"En {label} indicá quién leyó (by), qué entendiste al segundo, a los tres y a los seis "
                           "(seconds con 1, 3 y 6), qué entendiste al final (understood), qué esperás descubrir (expects), "
                           "por qué te irías (leave) y si mejora empezando por la segunda frase (secondLine).")
    _write_once(folder / f"{label}.json", {key: reaction[key] for key in KEPT if key in reaction})
    return _show(script, labels, pending[1]) if len(pending) > 1 else {"faltan": [], "sigue": "reveal"}


# A script may have been enriched with publication data or later reviews. Only
# script fields can enter the reader's copy, including inside shots and variants.
SCRIPT_FIELDS = frozenset({
    "cierre_tomas", "movimiento", "postura", "gesto", "transicion",
    "titulo", "descripcion", "gancho", "ganchos_extra", "lineas", "partes", "cierre", "cierres_extra", "cierre_como_decirlo",
    "dice", "texto", "tomas", "plano", "lugar", "accion", "placa", "pantalla", "como_decirlo", "formato",
    "nota", "angulo", "intencion", "forma", "pedido", "tipo", "palabra", "que", "segundos", "ritmo",
})


def _script_copy(value):
    if isinstance(value, dict):
        return {key: _script_copy(item) for key, item in value.items() if key in SCRIPT_FIELDS}
    if isinstance(value, list):
        return [_script_copy(item) for item in value]
    return value


def reveal(script, folder):
    """Open the whole script only when every first reaction is already stored."""
    labels = _order(script, folder)
    pending = _pending(labels, folder)
    if pending:
        raise ReadingError(f"Falta guardar la primera reacción a {', '.join(pending)} con react. El desarrollo sigue oculto.")
    notes = {label: _load(folder / f"{label}.json", f"Falta la reacción a {label}.") for label in labels}
    readers = {note.get("by") for note in notes.values()}
    if len(readers) != 1:
        raise ReadingError("Las reacciones son de personas distintas. Cada una hace su lectura en otra carpeta.")
    first = {"by": readers.pop(), "openings": openings_key(openings_of(script)), "shown": list(labels.values()),
             "reactions": {labels[label]: {key: note[key] for key in KEPT[1:] if key in note} for label, note in notes.items()}}
    return {"first": first, "script": _script_copy(script)}


def evidence(review):
    """List what is offered as proof without the author's conclusion, so the reader states their own."""
    if not isinstance(review, dict):
        raise ReadingError("La revisión tiene que ser un objeto con sus pruebas y aperturas.")
    return {"contrast": [{key: value for key, value in point.items() if key != "openings"}
                         for point in evidence_points(review).values()]}


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Lectura de un guion sin adelantar el desarrollo.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in (("start", "muestra la primera apertura, en orden al azar y sin notas"),
                              ("react", "guarda la reacción a esa apertura y muestra la siguiente"),
                              ("reveal", "muestra el guion completo después de guardar todas las reacciones"),
                              ("evidence", "muestra las citas usadas como prueba, sin la explicación de quien escribió")):
        command = commands.add_parser(name, help=description)
        command.add_argument("script", type=Path, help="el guion.json")
        if name == "evidence":
            command.add_argument("--review", type=Path, required=True, help="la revisión.json de quien escribió")
            continue
        command.add_argument("--folder", type=Path, required=True, help="carpeta privada de esta lectura")
        if name == "react":
            command.add_argument("--input", type=Path, required=True, help="la reacción en JSON")
    options = parser.parse_args(arguments)
    try:
        script = json.loads(options.script.read_text(encoding="utf-8"))
        if options.command == "evidence":
            result = evidence(json.loads(options.review.read_text(encoding="utf-8")))
        elif options.command == "react":
            result = react(script, options.folder, json.loads(options.input.read_text(encoding="utf-8")))
        else:
            result = (start if options.command == "start" else reveal)(script, options.folder)
    except (OSError, ValueError) as error:
        print(f"✗ read_script {options.command}: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
