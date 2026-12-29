"""Reveal the next passage only after recording the reader's current expectation."""
import argparse
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from script_lint.contrast import evidence_points  # noqa: E402
from script_lint.critique import (IMPRESSIONS, NEEDS_IMAGE, SECONDS, complete_reaction, critique_key,
                                  located, openings_key, same_context, valid_exposure, visible_actions)  # noqa: E402
from script_lint.reader_copy import closing_block, passages, reading_version, response_key, script_copy  # noqa: E402
from script_lint.evidence import meaningful  # noqa: E402
from script_lint.progress import check_application, complete_step  # noqa: E402
from script_lint.timeline import Timeline  # noqa: E402

STEP_FIELDS = ("at", "field", "quote", "understood", "expects", "question", "choice", "why")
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
            json.dump({**data, "record": critique_key(data)}, file, ensure_ascii=False, indent=2)
    except FileExistsError:
        raise ReadingError(f"Ya existe {path.name}. La primera reacción no se reemplaza. Usá otra carpeta para una "
                           "lectura nueva.") from None


def _load(path, reason, *, stored=True):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReadingError(reason) from None
    except ValueError:
        data = None
    if not isinstance(data, dict) or (stored and data.pop("record", None) != critique_key(data)):
        raise ReadingError(f"{path.name} está dañado. Empezá otra lectura en una carpeta nueva.")
    return data


def _order(script, folder):
    """Return which opening each label stands for, only for the same visible script."""
    order = _load(folder / ORDER, "Primero mostrá las aperturas con start.")
    openings = openings_of(script)
    if order.get("openings") != openings_key(openings):
        raise ReadingError("Las aperturas cambiaron desde que empezó esta lectura. Empezá otra en una carpeta nueva.")
    if order.get("version") != reading_version(script, openings):
        raise ReadingError("El guion cambió desde que empezó esta lectura. Empezá otra en una carpeta nueva.")
    labels = order.get("labels")
    versions = {f"G{number}" for number in range(1, len(openings) + 1)}
    if (not isinstance(labels, dict) or list(labels) != list(LABELS[:len(versions)])
            or set(map(str, labels.values())) != versions):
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
    _write_once(folder / ORDER, {"openings": openings_key(openings), "version": reading_version(script, openings),
                                 "labels": labels})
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
    if not valid_exposure(reaction) or reaction.get("at") != label:
        raise ReadingError(f"En {label} indicá la letra en at y el contexto clean o exposed con saw si viste pistas.")
    keys = (*KEPT, "context", "saw", "at")
    _write_once(folder / f"{label}.json", {"version": reading_version(script, openings_of(script)),
                                          **{key: reaction[key] for key in keys if key in reaction}})
    return _show(script, labels, pending[1]) if len(pending) > 1 else {"faltan": [], "sigue": "reveal"}


def _application(script, answer):
    """Use the formal review's transfer and usefulness checks before releasing any sources."""
    parts = script.get("lineas", script.get("partes", []))
    close = closing_block(script)
    normalized = {"forma": "", "pedido": {}, **script,
                  "cierre": close.get("texto"), "cierre_tomas": close.get("tomas"),
                  "partes": [part if isinstance(part, dict) else {"texto": part} for part in parts]}
    timelines = [Timeline(normalized, opening, WORDS_PER_SECOND) for opening in openings_of(script)]
    errors = []
    check_application(answer, script.get("intencion"), timelines, located, lambda _, message: errors.append(message))
    if errors:
        raise ReadingError(" ".join(errors))


def _answer(folder, at, first, incoming, validate):
    """Append one answer only. A retry never becomes an answer to the following passage."""
    path = folder / f"step-{at}.json"
    stored = path.exists()
    if not stored and incoming is None:
        return None
    reply = _load(path, "Falta la respuesta guardada.") if stored else incoming
    if not isinstance(reply, dict) or reply.get("at") != at or reply.get("by") != first["by"]:
        raise ReadingError(f"Se espera la respuesta de quien empezó la lectura al tramo {at}. Revisá by y at.")
    if not same_context(first, reply):
        raise ReadingError("Cambió el contexto. Empezá otra lectura y declaralo en saw. Para aprobar, pedí otra lectura a ciegas.")
    previous = response_key(first, None, None)
    if stored and reply.get("previous") != previous:
        raise ReadingError("El tramo guardado pertenece a otra versión.")
    validate(reply)
    if not stored:
        keys = ("summary", "transfer", "utility", "at") if at == "final" else STEP_FIELDS
        kept = {key: reply[key] for key in keys if key in reply}
        _write_once(path, {**kept, "by": first["by"], "previous": previous})
    return reply


def _continue(script, folder, first, incoming):
    first["steps"] = []
    for at, sample in passages(script):
        def validate(reply):
            if not complete_step(reply, at, sample):
                raise ReadingError(f"En {at} citá el tramo y completá understood, expects, question, choice y why.")

        reply = _answer(folder, at, first, incoming, validate)
        if reply is None:
            return {"at": at, "muestra": sample}
        if reply is incoming:
            incoming = None
        first["steps"].append({key: reply[key] for key in STEP_FIELDS if key in reply})
    reply = _answer(folder, "final", first, incoming, lambda answer: _application(script, answer))
    if reply is None:
        return {"at": "final", "faltan": ["summary", "transfer", "utility"]}
    if incoming is not None and reply is not incoming:
        raise ReadingError("La lectura ya está completa. Las respuestas no se reemplazan.")
    first["summary"] = reply["summary"]
    first["response"] = response_key(first, reply["transfer"], reply["utility"])
    return {"first": first, "transfer": reply["transfer"], "utility": reply["utility"], "script": script_copy(script)}


def reveal(script, folder, incoming=None):
    """Resume at the first unanswered passage. An input answers only that passage."""
    labels = _order(script, folder)
    pending = _pending(labels, folder)
    if pending:
        raise ReadingError(f"Falta guardar la primera reacción a {', '.join(pending)} con react. El desarrollo sigue oculto.")
    notes = {label: _load(folder / f"{label}.json", f"Falta la reacción a {label}.") for label in labels}
    version = reading_version(script, openings_of(script))
    for label, note in notes.items():
        if (not complete_reaction(note) or not meaningful(note.get("by")) or not valid_exposure(note)
                or note.get("at") != label or note.get("version") != version):
            raise ReadingError(f"La reacción a {label} está incompleta.")
    readers = {note.get("by") for note in notes.values()}
    if len(readers) != 1:
        raise ReadingError("Las reacciones son de personas distintas. Cada una hace su lectura en otra carpeta.")
    first = {"medium": "script", "version": version,
             "by": readers.pop(), "openings": openings_key(openings_of(script)), "shown": list(labels.values()),
             "reactions": {labels[label]: {key: note[key] for key in KEPT[1:] if key in note} for label, note in notes.items()}}
    contexts = {(note["context"], note.get("saw", "")) for note in notes.values()}
    if len(contexts) != 1:
        raise ReadingError("El contexto cambió durante la lectura. Empezá otra y declaralo en saw.")
    context, saw = contexts.pop()
    first["context"] = context
    if saw:
        first["saw"] = saw
    return _continue(script, folder, first, incoming)


def evidence(review):
    """List what is offered as proof without the author's conclusion, so the reader states their own."""
    if not isinstance(review, dict):
        raise ReadingError("La revisión tiene que ser un objeto con sus pruebas y aperturas.")
    return {"contrast": [{key: value for key, value in point.items() if key != "openings"}
                         for point in evidence_points(review).values()]}


def main(arguments=None):
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Lectura de un guion sin adelantar el desarrollo.")
    parser.add_argument("--version", action="version", version="read_script 2")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in (("start", "muestra la primera apertura, en orden al azar y sin notas"),
                              ("react", "guarda la reacción a esa apertura y muestra la siguiente"),
                              ("reveal", "muestra el próximo tramo y registra la respuesta con --input"),
                              ("evidence", "muestra las citas usadas como prueba, sin la explicación de quien escribió")):
        command = commands.add_parser(name, help=description, description=description, allow_abbrev=False)
        command.add_argument("script", type=Path, help="el guion.json")
        command.add_argument("--folder", type=Path, required=True, help="carpeta privada de esta lectura")
        if name == "evidence":
            command.add_argument("--review", type=Path, required=True, help="la revisión.json de quien escribió")
        if name in ("react", "reveal"):
            command.add_argument("--input", type=Path, required=name == "react", help="respuesta en JSON con by y at")
    options = parser.parse_args(arguments)
    try:
        script = json.loads(options.script.read_text(encoding="utf-8"))
        if not isinstance(script, dict):
            raise ReadingError("El guion tiene que ser un objeto JSON.")
        if options.command == "evidence":
            if "first" not in reveal(script, options.folder):
                raise ReadingError("Antes de ver las pruebas, completá los tramos y la aplicación con reveal.")
            result = evidence(json.loads(options.review.read_text(encoding="utf-8")))
        elif options.command == "react":
            result = react(script, options.folder, json.loads(options.input.read_text(encoding="utf-8")))
        elif options.command == "reveal":
            answer = _load(options.input, "Falta el archivo de respuesta.", stored=False) if options.input else None
            result = reveal(script, options.folder, answer)
        else:
            result = start(script, options.folder)
    except (OSError, ValueError) as error:
        print(f"✗ read_script {options.command}: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
