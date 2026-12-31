"""Follow what changes for the viewer, even while a question remains open."""
import re

from .evidence import explained
from .intrigue import GAP_REVIEW_SECONDS
from .timeline import CLOSING, OPENING, clean, match_quote

# What a passage can give. A pause to read or a needed limit also counts, one more question does not.
CHANGES = {"clue", "discard", "recognition", "data", "emotion", "decision", "proof", "reading", "limit", "payoff"}
NOTHING = "none"
HYPOTHESIS, MEASURED = "hypothesis", "measured"
ACTIONS = {"comment", "save", "share", "follow", "visit", "ask"}
SOLVED, STUCK = "solved", "stuck"
TEACHING = "educar"


def _map(entries, timelines, locate, reject):
    """Every spoken block needs an entry that says what would be lost without it."""
    covered, marks, idle, losses = set(), [], [], {}
    for entry in entries if isinstance(entries, list) else []:
        point = locate(timelines, entry)
        if not point:
            reject("map", "Citá en cada tramo una frase, placa o toma que esté en el guion.")
            continue
        where = f"{entry['at']} «{point.quote}»"
        covered.add(entry["at"])
        if not explained(entry.get("question")) and entry.get("question") != NOTHING:
            reject("map", f"En {where} anotá en question qué se sigue preguntando quien mira, o none si ya no queda ninguna.")
        if entry.get("change") == NOTHING:
            idle.append((point.start, entry))
            if not all(explained(entry.get(key)) for key in ("why", "effect", "fix")):
                reject("map", f"En {where} indicá qué se repite en why, qué queda sin entender en effect "
                              "y qué cambiarías en fix.")
        elif not isinstance(entry.get("change"), str) or entry["change"] not in CHANGES:
            reject("map", f"En {where} indicá qué cambia para quien mira. Elegí entre {', '.join(sorted(CHANGES))} o none.")
        elif not explained(entry.get("lost")):
            reject("map", f"Contá en lost qué se pierde si sacás {where}.")
        elif entry["lost"] in losses:
            reject("map", f"{where} y {losses[entry['lost']]} aportan lo mismo. Explicá la diferencia o sacá uno.")
        else:
            losses[entry["lost"]] = where
            marks.append(entry)
    blocks = [section for section, fields in timelines[0].fields.items()
              if re.fullmatch(r"B\d+", section) and any(fields["text"])]
    missing = [section for section in blocks if section not in covered]
    if missing:
        reject("map", f"Falta decir qué cambia en {', '.join(missing)}.")
    return marks, idle


def _waits(marks, timelines, locate, report):
    """An open question does not fill the time by itself."""
    for number, timeline in enumerate(timelines, 1):
        if timeline.silent:
            continue
        # The shared blocks start later after a longer opening, so each version places them on its own clock.
        points = [locate(timelines if entry["at"][0] == "G" else [timeline], entry) for entry in marks
                  if entry["at"] == f"G{number}" or entry["at"][0] != "G"]
        own = sorted((point.start, point.end) for point in points if point and point.section in timeline.fields)
        cursor = 0
        for start, end in [*own, (timeline.starts[CLOSING] / timeline.pace,) * 2]:
            if start - cursor > GAP_REVIEW_SECONDS:
                report["warnings"].append(
                    f"[G{number} progress.wait] De {cursor:.1f} a {start:.1f} s no se marcó ningún cambio, aunque quede una "
                    "pregunta abierta. Sacá ese tramo, adelantá la prueba o señalá qué permite leer o entender.")
            cursor = max(cursor, end)


def _risk(risk, idle, timelines, locate, reject):
    """The first reason to leave is a prediction until someone has watched the video."""
    if isinstance(risk, dict) and explained(risk.get("none")) and not idle:
        return
    point = locate(timelines, risk)
    if not point or not all(explained(risk.get(key)) for key in ("why", "fix", "effect")):
        reject("risk", "Citá el primer lugar donde alguien se iría, por qué (why), qué cambiarías (fix) y qué efecto "
                       "esperás (effect). Si no encontrás ninguno, explicalo en none.")
        return
    if idle and point.start > min(start for start, _ in idle):
        reject("risk", "Hay un tramo anterior sin ningún cambio. El primer riesgo es ese.")
    if risk.get("basis") not in (HYPOTHESIS, MEASURED) or (
            risk["basis"] == MEASURED and not explained(risk.get("source"))):
        reject("risk", "Indicá si es una hipótesis (hypothesis) o algo medido (measured) y, en ese caso, la fuente (source).")


# Keep full-match narrow: «guardá el comprobante» can be the useful part of a demonstration.
REQUEST_ONLY = re.compile(
    r"(?:(?:compartí|comparte|compartilo|compártelo|guardá|guarda|guardalo|guárdalo|comentá|comenta|mandá|mandalo)"
    r"(?: (?:esto|(?:este|el|mi|ese) (?:video|reel|post|mensaje)))?"
    r"(?: (?:con|a) (?:tus|los|mis) (?:amigos|contactos|seguidores|compañeros))?|"
    r"(?:seguime|seguinos|sígueme|suscribite|suscríbete|escribime|consultame|preguntame|dale (?:like|me gusta)|visitá mi perfil)|"
    r"(?:dejá|deja) (?:un|tu) comentario|(?:tocá|apretá) el botón)"
    r"(?: ahora| hoy| ya| por favor)*")


def request_only(anchor):
    """A request alone does not establish why someone would act, wherever it appears."""
    parts = re.split(r"[,;.!?¡¿]+|\s+(?:y|o)\s+", clean(anchor.get("quote")))
    requests = []
    for part in parts:
        words = " ".join(re.findall(r"\w+", part))
        if words and words not in {"por favor", "ahora", "hoy", "ya", "y", "o"}:
            requests.append(words)
    return bool(requests) and all(REQUEST_ONLY.fullmatch(words) for words in requests)


def _action(action, timelines, reject):
    """Asking for something is not a reason to do it."""
    if isinstance(action, dict) and explained(action.get("none")):
        return
    if (not isinstance(action, dict) or not isinstance(action.get("kind"), str)
            or action["kind"] not in ACTIONS or not explained(action.get("why"))):
        reject("action", f"Elegí una sola acción que le salga a quien mira ({', '.join(sorted(ACTIONS))}) y por qué. "
                         "Si no hay ninguna, explicalo en none.")
        return
    at = action.get("at")
    version = re.fullmatch(r"G([1-9]\d*)", at) if isinstance(at, str) else None
    timeline = timelines[min(int(version[1]), len(timelines)) - 1] if version else timelines[0]
    if request_only(action) or not timeline.locate_result({**action, "at": OPENING} if version else action):
        reject("action", "Citá qué parte del contenido da ganas de hacerlo. El pedido por sí solo no alcanza.")


def _order(order, reject):
    """Try the blocks in another order before defending the current one."""
    if (not isinstance(order, dict) or order.get("keep") not in ("original", "alternative")
            or not all(explained(order.get(key)) for key in ("alternative", "why"))):
        reject("order", "Compará el orden actual con otro (alternative), elegí cuál queda (keep) y por qué (why).")


def check_transfer(transfer, intention, timelines, locate, reject):
    """Repeating the title is not learning. Return whether the reader got stuck on a case the script does not tell."""
    if isinstance(transfer, dict) and explained(transfer.get("none")):
        if intention == TEACHING:
            reject("transfer", "Si el guion enseña, probalo con un caso que no cuente. En none solo va lo que no enseña.")
        return False
    if (not isinstance(transfer, dict) or not all(explained(transfer.get(key)) for key in ("case", "answer"))
            or transfer.get("verdict") not in (SOLVED, STUCK) or not locate(timelines, transfer)):
        reject("transfer", "Poné un caso nuevo (case), qué decidirías solo con lo que dice el guion (answer), la frase que te "
                           "lo permite o te deja a mitad de camino y si pudiste (solved) o no (stuck).")
        return False
    case = clean(transfer["case"])
    if any(match_quote(clean(value), case) for timeline in timelines
           for fields in (*timeline.fields.values(), *timeline.alternate_closings.values())
           for field in ("text", "card") for value in fields.get(field, [])):
        reject("transfer", "Ese caso ya está resuelto en el guion. Probá con otro que no aparezca.")
    if transfer["verdict"] == STUCK and not explained(transfer.get("fix")):
        reject("transfer", "Si no pudiste resolver el caso nuevo, proponé en fix qué dato o criterio falta.")
    return transfer["verdict"] == STUCK


def check_progress(critique, timelines, locate, report, reject):
    marks, idle = _map(critique.get("map"), timelines, locate, reject)
    _risk(critique.get("risk"), idle, timelines, locate, reject)
    _action(critique.get("action"), timelines, reject)
    _order(critique.get("order"), reject)
    _waits(marks, timelines, locate, report)
    return bool(idle)


def complete_step(step, at, sample):
    """A reaction cites the current screen, even for a silent demonstration or an alternate ending."""
    if not isinstance(step, dict) or step.get("at") != at or step.get("choice") not in ("stay", "leave"):
        return False
    field = step.get("field", "text")
    quote = clean(step.get("quote"))
    return (isinstance(field, str) and any(c.isalnum() for c in quote)
            and any(match_quote(clean(text), quote) for text in sample.get(field, []))
            and all(explained(step.get(key)) for key in ("understood", "why"))
            and all(step.get(key) == NOTHING or explained(step.get(key)) for key in ("expects", "question")))


def check_application(reply, intention, timelines, locate, reject):
    """Check the unprompted transfer and the value of the task before seeing the author's proof."""
    if not explained(reply.get("summary")):
        reject("summary", "Explicá con tus palabras qué entendiste al final en summary.")
    stuck = check_transfer(reply.get("transfer"), intention, timelines, locate, reject)
    task = reply.get("utility")
    if (not locate(timelines, task) or task.get("verdict") not in ("useful", "remove", "replan")
            or not all(explained(task.get(key)) for key in ("situation", "without", "why"))
            or (task["verdict"] != "useful" and not all(explained(task.get(key)) for key in ("fix", "effect")))):
        reject("utility", "Citá el paso decisivo, la situación real (situation), qué harías sin la herramienta (without) "
               "y qué observaste (why). Usá useful, remove o replan en verdict. Para cambiar algo, indicá effect y fix.")
    return stuck
