"""Pin the piece a rewrite is compared with, so an export or a rebuilt copy never passes for the original.

The record holds real paths and texts. Keep it out of the repository.
"""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from read_script import ReadingError, openings_of  # noqa: E402
from reel_contracts import (CUTS_MANIFEST_SUFFIX, MANIFEST_PIECES_KEY, MANIFEST_SOURCE_KEY, VIDEO_DIGEST,
                            WORDS_SUFFIX, video_digest)  # noqa: E402
from script_lint.critique import CLEAN, check_first_reading, valid_exposure  # noqa: E402
from script_lint.reader_copy import reading_version  # noqa: E402
from script_lint.timeline import clean  # noqa: E402
from script_lint.evidence import meaningful  # noqa: E402

SCHEMA = "slate.reference_piece/1"
VIDEO, CUTS, WORDS, RAW = "video", "cuts", "words", "raw"
SCRIPT, COMMENTS, READING, RESULTS = "script", "comments", "reading", "results"
# What each control needs, in the order a person would look for it.
CONTROLS = {
    RAW: ("Crudo", "Buscá la grabación que nombra la lista de cortes."),
    CUTS: ("Cortes", "Falta la lista de cortes junto al video. Sin ella no se sabe de qué toma sale cada frase."),
    WORDS: ("Diálogo", "Falta la transcripción junto al video."),
    SCRIPT: ("Guion", "Bajá el guion guardado y pasalo con --script."),
    COMMENTS: ("Comentarios", "Bajá los comentarios de esa versión y pasalos con --comments, aunque la lista esté vacía."),
    READING: ("Primera impresión", "Encargá la lectura a ciegas del guion original y pasala con --reading."),
    RESULTS: ("Resultados", "No hay métricas de esta versión. Nada de lo que se diga sobre su rendimiento está comprobado."),
}
SHA256 = re.compile(r"[0-9a-f]{64}")


class ReferenceProblem(ValueError):
    """The piece cannot be pinned without inventing a link."""


def _load(path, name):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ReferenceProblem(f"No se pudo leer {name}. {error}") from error


def _entry(path):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": video_digest(path)}


def _spoken(words):
    """Compare what is said without depending on the transcriber's punctuation."""
    entries = words if isinstance(words, list) else []
    text = " ".join(str(word.get("word", "")) for word in entries if isinstance(word, dict))
    return _plain(text)


def _plain(text):
    return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "


def _sources(manifest):
    pieces = manifest.get(MANIFEST_PIECES_KEY) or [manifest]
    return list(dict.fromkeys(piece[MANIFEST_SOURCE_KEY] for piece in pieces if piece.get(MANIFEST_SOURCE_KEY)))


def _beside(video):
    """Find what the export left next to the video. A missing file stays missing."""
    found = {}
    words, cuts = (video.with_name(video.stem + suffix) for suffix in (WORDS_SUFFIX, CUTS_MANIFEST_SUFFIX))
    if words.is_file():
        found[WORDS] = [_entry(words)]
    if cuts.is_file():
        found[CUTS] = [_entry(cuts)]
        sources = [cuts.parent / source for source in _sources(_load(cuts, "la lista de cortes"))]
        if sources and all(source.is_file() for source in sources):
            found[RAW] = [_entry(source) for source in sources]
    return found


def _check_reading(reading, script, author):
    """Accept only a first reaction to this script, by somebody who did not write it."""
    first = reading.get("first") if isinstance(reading, dict) else None
    if not isinstance(first, dict):
        raise ReferenceProblem("La primera impresión está incompleta. Usá lo que devuelve read_script.py reveal.")
    if not meaningful(first.get("by")) or _plain(first["by"]) == _plain(author):
        raise ReferenceProblem("La primera impresión tiene que ser de alguien que no escribió la pieza.")
    if script is None:
        raise ReferenceProblem("Pasá también el guion que se leyó con --script.")

    def reject(_, message):
        raise ReferenceProblem(f"La primera impresión está incompleta. {message}")

    try:
        openings = openings_of(script)
        check_first_reading(first, openings, {clean(first["by"])}, reject)
        if first.get("context") != CLEAN or not valid_exposure(first):
            raise ReferenceProblem("Encargá una lectura a ciegas a alguien que no conozca el dictamen.")
        if first.get("medium") != "script" or first.get("version") != reading_version(script, openings):
            raise ReferenceProblem("Repetí la lectura sobre esta versión completa del guion.")
    except ReadingError as error:
        raise ReferenceProblem(str(error)) from error


def _check_comments(comments, digest):
    if (not isinstance(comments, dict) or comments.get(VIDEO_DIGEST) != digest
            or not isinstance(comments.get(COMMENTS), list)):
        raise ReferenceProblem("Pasá la lista de comentarios con la huella comprobada del video de esa versión.")


def _check_results(results, digest):
    if not isinstance(results, dict) or results.get(VIDEO_DIGEST) != digest:
        raise ReferenceProblem("Esos resultados no son de este video. Una estimación o las métricas de otra versión no cuentan.")
    try:
        observed = date.fromisoformat(results["date"])
    except (TypeError, ValueError, KeyError) as error:
        raise ReferenceProblem("Indicá la fecha de la medición en formato AAAA-MM-DD.") from error
    if observed > date.today() or observed.isoformat() != results["date"] or not meaningful(results.get("source")):
        raise ReferenceProblem("Indicá de dónde salen los resultados y su fecha.")
    if (type(results.get("views")) is not int or results["views"] < 0
            or re.search(r"\b(?:estimaci|estimad|proyecci|simulad)", results["source"], re.I)):
        raise ReferenceProblem("Indicá las vistas observadas en la publicación. Una estimación no es una medición.")


def pin(video, record_path, *, author, said, script=None, comments=None, reading=None, results=None):
    """Create the record or fill what was pending. Nothing already pinned is replaced."""
    video, record_path = Path(video), Path(record_path)
    if not video.is_file():
        raise ReferenceProblem(f"No está el video {video.name}.")
    piece = _entry(video)
    previous = _load(record_path, "el registro") if record_path.exists() else None
    if previous and previous.get(VIDEO, {}).get("sha256") != piece["sha256"]:
        raise ReferenceProblem("El registro ya tiene otro original. Conservalo y usá otro archivo para esta pieza.")

    if not meaningful(author) or (previous and _plain(previous["author"]) != _plain(author)):
        raise ReferenceProblem("Indicá el autor original de la pieza. No se puede cambiar al completar la ficha.")

    if not said or not all(isinstance(phrase, str) and _plain(phrase).strip() for phrase in said):
        raise ReferenceProblem("Indicá con --said una frase que se oiga en la pieza.")
    found = _beside(video)
    if WORDS in found:
        spoken = _spoken(_load(found[WORDS][0]["path"], "la transcripción"))
        quotes = dict.fromkeys([*(previous or {}).get("said", []), *said])
        lost = [phrase for phrase in quotes if _plain(phrase) not in spoken]
        if lost:
            raise ReferenceProblem(f"En este video no se dice «{'», «'.join(lost)}». Buscá la pieza por lo que se oye, no por el título.")
    given = {SCRIPT: script, COMMENTS: comments, READING: reading, RESULTS: results}
    contents = {role: _load(path, CONTROLS[role][0].lower()) for role, path in given.items() if path}
    if READING in contents:
        stored = (previous or {}).get("files", {}).get(SCRIPT)
        if stored and SCRIPT not in contents and _state(stored)[0] != "confirmed":
            raise ReferenceProblem("El guion fijado cambió o falta. Recuperá el original antes de sumar la lectura.")
        read_script = contents.get(SCRIPT) or (_load(stored[0]["path"], "el guion") if stored else None)
        _check_reading(contents[READING], read_script, author)
    if COMMENTS in contents:
        _check_comments(contents[COMMENTS], piece["sha256"])
    if RESULTS in contents:
        _check_results(contents[RESULTS], piece["sha256"])
    found.update({role: [_entry(given[role])] for role in contents})

    files = dict((previous or {}).get("files", {}))
    for role, entries in found.items():
        kept = files.setdefault(role, entries)
        if [entry["sha256"] for entry in kept] != [entry["sha256"] for entry in entries]:
            raise ReferenceProblem(f"{CONTROLS[role][0]} · ya hay otro archivo fijado. No se reemplaza.")
    record = {"schema": SCHEMA, "author": (previous or {}).get("author", author),
              "said": (previous or {}).get("said", list(said)), VIDEO: (previous or {}).get(VIDEO, piece), "files": files}
    if record != previous:
        record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def _state(entries):
    for entry in entries:
        path = Path(entry["path"])
        if not path.is_file():
            return "lost", f"Ya no está {path.name.strip()}."
        if video_digest(path) != entry["sha256"]:
            return "changed", f"{path.name.strip()} cambió desde que se fijó."
    return "confirmed", ""


def check(record_path):
    """Return the state of every link. What is missing is named and never filled in."""
    record = _load(record_path, "el registro")
    if not isinstance(record, dict) or record.get("schema") != SCHEMA:
        raise ReferenceProblem("Ese archivo no es un registro de la pieza de referencia.")
    report = {VIDEO: _state([record[VIDEO]])}
    for role, (_, missing) in CONTROLS.items():
        entries = record["files"].get(role)
        report[role] = _state(entries) if entries else ("pending", missing)
    for role, validate in ((COMMENTS, _check_comments), (RESULTS, _check_results)):
        if report[role][0] == "confirmed":
            validate(_load(record["files"][role][0]["path"], CONTROLS[role][0]), record[VIDEO]["sha256"])
    if report[WORDS][0] == "confirmed":
        spoken = _spoken(_load(record["files"][WORDS][0]["path"], "la transcripción"))
        if not record.get("said") or any(_plain(text) not in spoken for text in record["said"]):
            raise ReferenceProblem("La transcripción no confirma las frases del registro.")
    if report[READING][0] == report[SCRIPT][0] == "confirmed":
        _check_reading(_load(record["files"][READING][0]["path"], "la lectura"),
                       _load(record["files"][SCRIPT][0]["path"], "el guion"), record["author"])
    return report


def is_original(record_path, candidate):
    """Tell the original from any other export, given a file or the digest of a downloaded copy."""
    record = _load(record_path, "el registro")
    digest = candidate if SHA256.fullmatch(str(candidate)) else _entry(candidate)["sha256"]
    return record[VIDEO]["sha256"] == digest


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Fija la pieza original antes de reescribirla y nombra lo que falta.")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("pin", help="fija el original o completa lo que estaba pendiente")
    command.add_argument("video", type=Path)
    command.add_argument("--record", type=Path, required=True, help="registro privado, fuera del repositorio")
    command.add_argument("--author", required=True, help="quién escribió la pieza")
    command.add_argument("--said", action="append", default=[], help="frase que se oye en la pieza")
    for role in (SCRIPT, COMMENTS, READING, RESULTS):
        command.add_argument(f"--{role}", type=Path)
    command = commands.add_parser("check", help="comprueba cada archivo y lista los pendientes")
    command.add_argument("record", type=Path)
    command = commands.add_parser("compare", help="dice si un archivo o una huella es el original")
    command.add_argument("record", type=Path)
    command.add_argument("candidate")
    options = parser.parse_args(arguments)
    try:
        if options.command == "compare":
            original = is_original(options.record, options.candidate)
            print("✓ Es la pieza original." if original else
                  "✗ No es la pieza original. Tratala como otra versión o una reconstrucción y decilo al compararla.")
            return 0 if original else 1
        if options.command == "pin":
            pin(options.video, options.record, author=options.author, said=options.said,
                **{role: getattr(options, role) for role in (SCRIPT, COMMENTS, READING, RESULTS)})
            report = check(options.record)
        else:
            report = check(options.record)
    except (OSError, ValueError) as error:
        print(f"✗ reference_piece {options.command}: {error}", file=sys.stderr)
        return 1
    marks = {"confirmed": "✓", "pending": "… pendiente ·", "changed": "✗", "lost": "✗"}
    for role, (state, detail) in report.items():
        name = "Video" if role == VIDEO else CONTROLS[role][0]
        print(" ".join(filter(None, (marks[state], name, detail and f"· {detail}"))))
    # A piece that was never published has no results. That is stated and does not stop the rewrite.
    valid = all(state == "confirmed" or (role == RESULTS and state == "pending")
                for role, (state, _) in report.items())
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
