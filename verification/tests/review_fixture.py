"""Small finished review for the public director and upload checks."""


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
