"""Read private evidence alongside a checked script without changing its editorial grade."""
from collections import defaultdict
from datetime import date
from math import isfinite

GROUPS = {"target": "público buscado", "outside": "otro público"}
MODES = {"free": "libre", "interrupted": "interrumpida", "forced": "obligatoria",
         "informed": "con pausas", "comparison": "comparación posterior"}
ANSWERS = {"stop": "Paró", "pace": "Ritmo", "understood": "Entendió", "expects": "Esperaba",
           "transfer": "Transferencia"}
SOURCES = {"export": "exportación", "capture": "captura", "manual": "carga manual"}
PENDING = "Retención a los 3 s pendiente. El promedio y las vistas no reconstruyen la curva."


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _fields(record, *keys):
    for key in keys:
        value = record.get(key) if isinstance(record, dict) else None
        _require(isinstance(value, str) and value.strip() and len(value.splitlines()) == 1,
                 f"Revisá {key}. Hace falta un texto en una línea.")


def _date(record, key):
    _fields(record, key)
    try:
        return date.fromisoformat(record[key])
    except ValueError as error:
        raise ValueError(f"Usá AAAA-MM-DD en {key}.") from error


def _same_case(record, case):
    other = record.get("case")
    return other == case and other["synthetic"] is case["synthetic"]


def _participants(rows, case, predicted):
    _require(isinstance(rows, list), "Usá una lista en participants.")
    groups = defaultdict(list)
    people = {}
    for row in rows:
        _fields(row, "code", "conditions", "group", "mode")
        _require(row.get("source") == "participant" and row.get("authorized") is True,
                 "Incluí solo respuestas autorizadas de participantes.")
        viewed = _date(row, "date")
        _require(_same_case(row, case) and viewed >= predicted,
                 "Revisá la versión y la fecha de la exposición.")
        code, group, mode = row["code"], row["group"], row["mode"]
        _require(group in GROUPS and mode in MODES, "Revisá el público y el tipo de exposición.")
        exposure = mode if mode in ("comparison", "informed") else "first"
        previous, seen = people.setdefault(code, (group, {}))
        _require(group == previous and exposure not in seen, "Revisá el público o la exposición repetida.")
        seen[exposure] = viewed
        if "first" in seen:
            _require(seen["first"] == min(seen.values()),
                     "La primera exposición no puede ser posterior a una lectura informada o una comparación.")
        details = [row["conditions"]]
        for key, label in (("continued", "Quiso seguir"), ("replay", "Volvió a mirar")):
            if row.get(key) is not None:
                _require(mode == "free" and isinstance(row[key], bool),
                         "Solo la primera exposición libre admite continued y replay como sí o no.")
                details.append(f"{label} · {'sí' if row[key] else 'no'}")
        for key, label in ANSWERS.items():
            if row.get(key) is not None:
                _fields(row, key)
                details.append(f"{label} · {row[key]}")
        _require(len(details) > 1, "Falta registrar qué pasó en la exposición.")
        groups[group, mode].append(f"- {row['date']} · " + " / ".join(details))
    if not people:
        return ["Sin participantes. Comprensión, expectativa, interés y transferencia pendientes."]
    lines = [f"Participantes únicos · {len(people)}. Lectura cualitativa. Solo la primera exposición libre indica interés."]
    for (group, mode), answers in groups.items():
        lines.extend([f"**{GROUPS[group]} · {MODES[mode]} · {len(answers)}**", *answers, ""])
    return lines[:-1]


def _platform(metrics, window, case, predicted):
    if window is None:
        _require(metrics is None, "Falta identificar la publicación y la ventana.")
        return ["Sin publicación registrada.", PENDING]
    _fields(window, "network")
    _require(case["cut"] and predicted <= _date(window, "publishedAt") <= _date(window, "start")
             <= _date(window, "end"), "Revisá el corte, la fecha de predicción y la ventana publicada.")
    lines = [f"{window['network']} · publicación {window['publishedAt']} · {window['start']} a {window['end']}."]
    if metrics is None:
        return lines + ["Mediciones pendientes.", PENDING]
    _fields(metrics, "source")
    _require(_same_case(metrics, case) and metrics.get("window") == window
             and _date(metrics, "capturedAt") >= _date(window, "end") and metrics["source"] in SOURCES,
             "Verificá la cuenta, el corte, la versión, la ventana y la fuente de las mediciones.")
    observed = []
    for key, unit in (("views", "vistas"), ("averageSeconds", "s de promedio"), ("initialRetention", "%")):
        value = metrics.get(key)
        if value is None:
            continue
        _require(type(value) in (int, float) and value >= 0 and (type(value) is int or isfinite(value))
                 and (key != "views" or type(value) is int) and (key != "initialRetention" or value <= 100),
                 f"Revisá la medición de {key}.")
        prefix = "Retención a los 3 s · " if key == "initialRetention" else ""
        observed.append(f"{prefix}{str(value).replace('.', ',')} {unit}")
    _require(observed, "Sin mediciones, dejá platform en null.")
    lines.append(f"{SOURCES[metrics['source']]} del {metrics['capturedAt']} · " + " · ".join(observed))
    if metrics.get("initialRetention") is None:
        lines.append(PENDING)
    lines.append("Estas mediciones no explican emociones ni causas de abandono.")
    return lines


def calibration_lines(data, critique, result):
    """Keep the prediction tied to the exact reading and display each account separately."""
    _fields(data, "critique", "conditions", "experiment")
    case = data.get("case")
    _fields(case, "account", "opening", "fingerprint")
    if case.get("cut") is not None:
        _fields(case, "cut")
    _require("cut" in case and isinstance(case.get("synthetic"), bool), "Indicá cut y synthetic.")
    opening = case["opening"]
    variants = result.get("variants")
    _require(isinstance(variants, list), "Repetí el control para identificar las aperturas.")
    variant = next((v for v in variants if isinstance(v, dict) and v.get("label") == opening), None)
    _require(variant and "durationSeconds" in variant and opening in critique["first"]["reactions"]
             and case["fingerprint"] == result.get("fingerprint") == critique.get("fingerprint")
             and data["critique"] == result["reading"]["critique"], "La versión o la lectura no coincide con el control.")
    predicted = _date(data, "predictedAt")
    first = critique["first"]["reactions"][opening]
    duration = str(variant["durationSeconds"]).replace(".", ",")
    mark = "SINTÉTICO · " if case["synthetic"] else ""
    lines = [f"**{mark}{case['account']} · {case['cut'] or 'sin corte'} · {opening}**",
             f"Predicción editorial del {predicted} · {duration} s estimados. {data['conditions']}",
             f"El lector entendió · {first['understood']} Esperaba · {first['expects']} "
             f"Posible abandono · {first['leave']}"]
    risk = critique["risk"]
    if risk.get("none"):
        lines.append(f"Sin tramo vulnerable identificado. {risk['none']}")
    else:
        if risk.get("basis") == "measured":
            lines.append(f"Medición citada en la revisión · {risk['source']}")
        lines.append(f"Lectura con {critique['best']['at']} · {risk['at']} «{risk['quote']}». "
                     f"Hipótesis · {risk['why']} Prueba · {risk['fix']} Resultado esperado · {risk['effect']}")
    rows, metrics = data.get("participants"), data.get("platform")
    lines.extend(["", "**Participantes**", "", *_participants(rows, case, predicted),
                  "", "**Plataforma**", "", *_platform(metrics, data.get("window"), case, predicted)])
    if rows or metrics:
        _fields(data, "contrast")
        lines.extend(["", f"**Interpretación por comprobar.** {data['contrast']}"])
    lines.extend(["", f"**Próxima prueba para {case['account']}.** {data['experiment']}"])
    return lines
