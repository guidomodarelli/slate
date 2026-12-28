"""Choose an illustration from the spoken idea and the explicitly selected audience."""
from dataclasses import dataclass
from pathlib import Path
import re

import kinetic_paths
from director.profile_data import local_path, read_record
from reel_contracts import PROFILE_PATTERN, profile_file
from editorial_lint.context import project_records

# A choice can change how an idea is drawn but cannot change its meaning.
AI_SYMBOLS = {"dialogue": ("dialogue", "dialogue_reply"), "robot_chat": ("robot_head", "robot_reply")}
DEFAULT_AI = "dialogue"


def ai_symbol(output):
    """An unassigned project never inherits the speaker from the installation or a source clip."""
    profile = ""
    selected = {}
    for project, record in project_records(output):
        if not selected:
            selected = read_record(local_path(Path(project).parent.resolve(), "symbols.json"))
        profile = dict(record).get("para", "").casefold()
        if profile:
            break
    settings = {}
    if profile and PROFILE_PATTERN.fullmatch(profile):
        path = profile_file(Path(kinetic_paths.REPO_FOLDER).resolve() / "profiles", profile, "symbols.json")
        settings = read_record(path)
    symbol = selected.get("ai", settings.get("ai", DEFAULT_AI))
    if not isinstance(symbol, str) or symbol not in AI_SYMBOLS or (settings.keys() | selected.keys()) - {"ai"}:
        raise ValueError("Revisá symbols.json. Para ai elegí dialogue o robot_chat.")
    if symbol == "robot_chat" and settings.get("ai") != symbol:
        raise ValueError("Revisá symbols.json. El perfil tiene que habilitar el uso de su mascota.")
    return symbol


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
    "work": Concept("trabajo trabajar tareas tarea oficina empleo laburo", ("tasks_pending",), "entrance"),
    "same_hours": Concept("", ("tasks_open", "tasks_first", "tasks_next", "tasks_done"), "entrance"),
    "mechanism": Concept("engranaje engranajes engrane", ("gear",), "air"),
    "hardware": Concept("cpu chip procesador procesadores microprocesador", ("processor", "processor_active"), "air"),
    "client": Concept("cliente", ("client",), "entrance"),
    "consultation": Concept("", ("phone_unread", "chat"), "entrance"),
    "script": Concept("guion guiones", ("contract_blank", "review_page"), "air"),
    "clients": Concept("clientes fila", ("client", "queue"), "entrance"),
    "documents": Concept("documento documentos archivo archivos papeles", ("review_page",), "air"),
    "report": Concept("informe informes grafico graficos", ("report",), "air"),
    "paperwork": Concept("acta actas reclamo reclamos escrito escritos descargo descargos",
                         ("folder", "contract_blank"), "air"),
    "ticket": Concept("multa multas", ("traffic_ticket",), "air"),
    "research": Concept("ley leyes normativa bibliografia fuente-oficial", ("book", "magnifier"), "discovery"),
    "pdf": Concept("pdf", ("pdf_file",), "air"),
    "ai": Concept("ia i.a inteligencia-artificial", AI_SYMBOLS[DEFAULT_AI], "discovery"),
    "problem": Concept("error errores problema problemas falla fallo riesgo peligro dificultades", ("warning",), "problem"),
    "outcome": Concept("resultado resultados", ("review_page",), "discovery"),
    "result": Concept("resuelto resuelta verificado verificada revisado revisada aprobada aprobado correcto correcta logrado",
                      ("review_page", "report_checked"), "verification"),
    "worry": Concept("preocupado preocupada miedo estres angustia nervioso nerviosa", ("worried",), "problem"),
    "relief": Concept("alivio felicidad feliz alegria tranquilo tranquila emocion emocionado emocionada", ("relieved",), "closing"),
}
LOOKUP = {term: key for key, concept in CONCEPTS.items() for term in concept.words.split()}
UNCHANGED_HOURS = re.compile(
    r"\b(?:sin (?:sumar|agregar|meter|aumentar|trabajar) (?:mas )?horas|mismas horas|"
    r"sin trabajar mas$|sin (?:alargar|extender) (?:la |tu )?jornada)\b"
)
CONFIRMATION_MARKERS = frozenset("esta estan es quedo quedaron queda fue fueron ya dejalo dejala dejarlo dejarla".split())
PROCESSOR_CONTEXT = frozenset("pc computadora computador celular telefono movil ordenador notebook tablet equipo".split())


def literal_concept(tokens, group, index):
    """Require evidence of confirmation and distinguish hardware from software or appliances."""
    term = tokens[index]
    following = tokens[index+1:min(index+4, group.stop)]
    if term == "inteligencia" and following[:1] == ["artificial"]:
        return "ai"
    if term == "fuente" and following[:1] == ["oficial"]:
        return "research"
    if term in {"cliente", "clientes"}:
        # A customer question is a conversation, not a queue at a counter.
        nearby = tokens[max(group.start, index-4):min(group.stop, index+5)]
        if {"pregunta", "preguntas", "consulta", "consultas", "mensaje", "mensajes"}.intersection(nearby):
            return "consultation"
    key = LOOKUP.get(term)
    if key == "hardware" and following:
        needs_context = following[0] in {"de", "del"} or (
            following[0] == "para" and term in {"procesador", "procesadores"})
        if needs_context and not PROCESSOR_CONTEXT.intersection(following[1:]):
            return None
    if key == "result" and index > group.start:
        previous = tokens[index-1]
        # Accept a confirmed document and reject a pending request for verification.
        if previous not in CONFIRMATION_MARKERS and LOOKUP.get(previous) not in {"documents", "pdf", "report"}:
            return None
    return key


def time_expression(tokens, group):
    """Return the span of the unchanged-hours expression, including any work qualifier."""
    line = " ".join(tokens[group.start:group.stop])
    match = UNCHANGED_HOURS.search(line)
    if not match:
        return None
    complement = line[match.end():].split()
    start = group.start + line[:match.start()].count(" ")
    stop = start + len(match.group().split())
    if len(complement) >= 2 and complement[0] == "de":
        if complement[1] not in {"trabajo", "oficina", "laburo"}:
            return None
        stop += 2
    return range(start, stop)
