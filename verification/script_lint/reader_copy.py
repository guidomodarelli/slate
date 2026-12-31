"""The audience-visible script used by the reader and by the later review."""
import hashlib
import json

# A script may have been enriched with publication data or later reviews. Only
# script fields can enter the reader's copy, including inside shots and variants.
SCRIPT_FIELDS = frozenset({
    "cierre_tomas", "movimiento", "postura", "gesto", "transicion",
    "descripcion", "gancho", "ganchos_extra", "lineas", "partes", "cierre", "cierres_extra", "cierre_como_decirlo",
    "dice", "texto", "tomas", "plano", "lugar", "accion", "placa", "pantalla", "como_decirlo", "formato",
    "forma", "tipo", "palabra", "que", "segundos", "ritmo",
})


def script_copy(value):
    if isinstance(value, dict):
        return {key: script_copy(item) for key, item in value.items() if key in SCRIPT_FIELDS}
    if isinstance(value, list):
        return [script_copy(item) for item in value]
    return value


def closing_block(script):
    ending = script.get("cierre")
    close = dict(ending) if isinstance(ending, dict) else {"texto": ending}
    if script.get("cierre_tomas"):
        close["tomas"] = script["cierre_tomas"]
    return close


def reading_version(script, openings):
    """Identify the same visible content in the authoring file and the kit's recording order."""
    def line(value, key):
        fields = value if isinstance(value, dict) else {key: value}
        return {name: fields[name] for name in (key, "placa", "pantalla", "tomas", "como_decirlo") if fields.get(name)}

    ending = line(closing_block(script), "texto")
    if script.get("cierre_como_decirlo"):
        ending["como_decirlo"] = script["cierre_como_decirlo"]
    parts = [line(item, "texto") for item in script.get("lineas", script.get("partes", []))]
    shown = [[line(opening, "dice") for opening in openings], parts, ending, script.get("cierres_extra") or [],
             script.get("descripcion") or "", script.get("forma") or ""]
    payload = json.dumps(script_copy(shown), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def passages(script):
    """Present one meaning block at a time, without delivery notes or production metadata."""
    lines = script.get("lineas", script.get("partes", []))
    for number, value in enumerate(lines, 1):
        part = value if isinstance(value, dict) else {"texto": value}
        yield f"B{number}", _sample(part)
    close = closing_block(script)
    if any(close.values()):
        yield "C", _sample(close)
    yield from alternate_closings(script)
    if script.get("descripcion"):
        yield "D", {"text": [script["descripcion"]]}


def alternate_closings(script):
    """Label each closing option with the same passage identifier shown during the reading."""
    for number, value in enumerate(script.get("cierres_extra") or [], 2):
        yield f"C{number}", _sample(value if isinstance(value, dict) else {"texto": value})


def _sample(part):
    sample = {"text": [part.get("texto")], "card": [part.get("pantalla")],
              "shot": [item.get("accion") for item in part.get("tomas") or [] if isinstance(item, dict)]}
    return {key: [value for value in values if isinstance(value, str) and value] for key, values in sample.items()}


def response_key(first, transfer, utility):
    """Detect copying only part of the frozen response into another revision."""
    fields = ("by", "context", "saw", "shown", "version", "reactions", "steps", "summary")
    values = [first.get(key) for key in fields]
    return hashlib.sha256(json.dumps([values, transfer, utility], sort_keys=True).encode()).hexdigest()
