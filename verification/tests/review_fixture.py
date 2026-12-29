"""Small finished review for the public director and upload checks."""
import json
from pathlib import Path



def audience_review(duration=8):
    notes = {
        "clarity": (.34, "Se entiende que alguien quiere cotizar."),
        "curiosity": (.42, "Queda por saber qué le pidieron."),
        "surprise": (.95, "El punto de la pregunta resulta ser la llave."),
        "recall": (1.35, "Se recuerda que la consulta nace de un reel."),
        "identification": (.45, "El productor reconoce la dependencia de las recomendaciones."),
        "desire": (.78, "Quiere recibir una consulta concreta de otra persona."),
        "originality": (1.16, "La llave descubre el auto del comprador."),
        "action": (1.72, "Se pide escribir para una demostración con una pregunta."),
    }
    return {
        "disagreements": [],
        "coverage": [{"by": "Editor", "pass": mode, "at": 0, "until": duration}
                     for mode in ("silent", "sound")],
        "first_view": {"frame": "El destinatario vende seguros de autos.",
                       "one": "El mensaje es un ejemplo de consulta.",
                       "three": "Se transforma una pregunta en video.",
                       "question": "¿Cómo llegó la consulta?",
                       "exit": {"at": 1.21, "evidence": "Después del giro podría perderse el propósito."}},
        "creative": {key: {"at": at, "evidence": note} for key, (at, note) in notes.items()},
        "challenge": {"at": 1.16, "alternative": "El cliente desliza la foto hasta la mesa del asesor.",
                      "keep": "La llave enlaza la pregunta con el auto sin sumar otro foco al título."},
        "arc": [{"at": .3, "energy": 3, "picture": "Primera consulta", "sound": "Entrada de bajo"},
                {"at": 3., "energy": 1, "picture": "Lectura de la pregunta", "sound": "Cae la base"},
                {"at": 6., "energy": 2, "picture": "Se descubre el auto", "sound": "Entra el motor"}],
        "learning": {"rule": "La guía de montaje ya cubre la entrada de la pregunta.",
                     "verifier": "El control detectó los mensajes superpuestos.",
                     "reviewer": "Se agregó revisar el primer instante de distracción."},
    }


TEMPLATE = Path(__file__).resolve().parents[2] / "plantillas/relato.json"


def example():
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def ratings():
    data = {"autonomy": "La taza desaparece bajo la pila.",
            "low_load": "Las dos manos contienen una sola caída.",
            "hook": "Una pila se desmorona antes del primer segundo.",
            "story": "La mano se queda sin acceso al café.",
            "curiosity": "Queda una esquina de la taza asomando.",
            "transformation": "Desaparece el lugar libre sobre la mesa.",
            "continuity": "La misma taza se entrevé entre papeles.",
            "complementarity": "La pregunta hablada nombra el trabajo repetitivo."}
    return {key: dict(score=9, evidence=evidence, at=.35) for key, evidence in data.items()}


def case():
    plan = example()
    plan["scenes"] = plan["scenes"][:1]
    first = dict(reviewer="Revisor sin contexto", context="Solo llegó un corte mudo.",
                 source_sha256="a" * 64, source_duration=2, hook="Papeles caen de arriba.", story="La oficina se llena de papel.",
                 protagonist="Quien trabaja en la oficina.", problem="Se queda sin espacio.",
                 action="Ataja otra pila.", result="Se tapa la taza.", benefit="Se ve cuánto desborda la mesa.",
                 uncertainties=[])
    note = dict(id="caida", at=.4, observed="Queda apenas un borde de la taza al caer la pila.",
                aid="El borde de la taza permite seguir la caída.", shown={},
                decision="Mantener la taza visible hasta que la tapa el papel.",
                utility="Introduce el trabajo.", load="Se sigue un gesto.", continuity="La taza permanece en el plano.",
                dependency="independiente")
    review = dict(round=1, prior_knowledge=False, autonomy_sha256=first["source_sha256"], retained=[],
                  comparison="La pila introduce trabajo pendiente.", casual="Se sigue sin pausar.",
                  hook="La mesa queda cubierta de un golpe.", reading="La caída aporta el sentido.",
                  interest="Hay una taza debajo.", layers="La voz agrega el oficio.",
                  regression="La primera hoja sigue cayendo en el acto inicial.",
                  scenes=[note], ratings=ratings(), findings=[])
    report = dict(narrative=review, reviewer=dict(editorial=first["reviewer"], realization="Realización externa"))
    return plan, first, report
