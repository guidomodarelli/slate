"""Keep crew directions and busywork for the example out of what the audience hears."""
import re

from .timeline import clean

# Labels and stage directions only. «Mirá lo que aparece en pantalla» is a normal thing to say.
CREW_NOTE = re.compile(
    r"^en pantalla\s*:|^(?:placa|rótulo|plano|toma|música|efecto|narrador|voz en off)\s*(?::|\d+\s*[:.])|^en edición,|"
    r"[(\[]\s*(?:pausa|corte|zoom|plano|placa|rótulo|mostr(?:ar|á)|señal(?:ar|á)|música|efecto|silencio)\b[^)\]]*[)\]]|"
    r"\b(?:corte a (?:pantalla|cámara|plano|negro)|en edición, (?:poné|mostrá|agregá|sumá))\b"
)
MESSAGES = r"(?:mensajes?|consultas?|chats?|conversaci(?:ón|ones)|audios?|comentarios?)"
MADE_UP = r"(?:inventad[oa]s?|fictici[oa]s?|imaginari[oa]s?|fals[oa]s?|de (?:prueba|mentira|ejemplo)(?! de\b))"
# Work nobody would do outside the demonstration. Real messages the person already has are fine.
BUSYWORK = re.compile(
    rf"\b(?:pegá|copiá)\s+(?:\w+\s+){{0,3}}{MESSAGES}\s+{MADE_UP}\b|"
    rf"\busá\s+(?:una letra|un número)\s+por\s+{MESSAGES}\b|"
    r"\bimaginá (?:\w+ ){0,3}(?:compradores|clientes|personas)(?: \w+){0,3} y (?:redactá|escribí) qué te preguntarían\b|"
    rf"\b(?:invent(?:á|ate|ás)|simul(?:á|ás)|fabric(?:á|ás))\s+(?:\w+\s+){{0,3}}{MESSAGES}\b|"
    rf"\b(?:(?:arm|cre|prepar|redact)(?:á|ás|ate)|escrib(?:í|ís|ite))\s+(?:\w+\s+){{0,3}}{MESSAGES}"
    rf"(?:\s+{MADE_UP}|,?\s+como si te (?:l[oa]s? )?hubieran? (?:mandado|enviado)|"
    r"\s+por cada (?:cliente|persona) que te imagines)\b|"
    rf"\b(?:pon(?:é|és|ele|eles)|asign(?:á|ás|ale|ales)|anot(?:á|ás|ale|ales))\s+(?:una letra|un número)\s+a\s+"
    rf"(?:cada|tus|los|las|esos|esas)\s+(?:\w+\s+)?{MESSAGES}\b"
)


def check_spoken(script, openings, flag):
    """Any profile. Cards, shots and private notes may name the production freely."""
    spoken = [(f"G{number}", opening.get("dice")) for number, opening in enumerate(openings, 1)]
    spoken += [(f"B{number}", part.get("texto")) for number, part in enumerate(script.get("partes", []), 1)]
    spoken += [(f"C{number}", closing)
               for number, closing in enumerate([script.get("cierre"), *(script.get("cierres_extra") or [])], 1)]
    for location, value in spoken:
        text = clean(value)
        if CREW_NOTE.search(text):
            flag(f"{location} spoken.direction", "Se leería en voz alta una indicación de cámara o de edición. "
                 "Pasala a la toma o a la placa y dejá solo lo que se dice.")
        if BUSYWORK.search(text):
            flag(f"{location} task.busywork", "Le pedís a quien mira que fabrique material para seguir el ejemplo. Mostralo "
                 "vos o partí de algo que ya tiene. Si el ejercicio le sirve por sí mismo, explicá para qué.")
