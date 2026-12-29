"""Keep an illustrated inquiry believable: one channel, one client, one car, no question already answered and no
comment under the publication it inspired."""
import re

COMMENT = "comentario"
CHANNELS = (COMMENT, "directo", "historia", "whatsapp", "llamada", "correo", "presencial")
EXAMPLE = "ejemplo"
DOCUMENTED = "documentado"
FIELD_NAMES = frozenset(
    "marca modelo año patente versión nombre apellido teléfono correo dirección localidad edad "
    "día fecha hora horario lugar precio importe monto cantidad vencimiento estado motivo".split())
CONNECTORS = frozenset("a al con de del e el en la las los o por su sus tu tus un una y".split())
# Two or more names in one shot repeat the list the voice is already saying. A single word usually identifies.
MIN_LISTED_FIELDS = 2
SPOKEN = ("subtitulo", "transcripcion")


def _words(value):
    return re.findall(r"\w+", value.casefold())


def _known(facts, where):
    if not isinstance(facts, dict):
        raise ValueError(f"{where} · en gives anotá cada dato con su valor")
    known = {}
    for name, value in facts.items():
        if not _words(name) or not isinstance(value, str) or not _words(value):
            raise ValueError(f"{where} · completá el valor de {name or 'cada dato'}")
        known[" ".join(_words(name))] = value
    return known


def _labels(scene):
    """Captions repeat the voice on purpose, so they never count as labels."""
    return [element for element in scene["text"] if element["source"] not in SPOKEN]


def _listed_fields(scene, delivered):
    """A label discarded from the final video no longer repeats anything."""
    names = set()
    for element in filter(delivered, _labels(scene)):
        words = [word for word in _words(element["value"]) if word not in CONNECTORS]
        if words and all(word in FIELD_NAMES for word in words):
            names.update(words)
    return names


def check_fields(scene, where, require, delivered):
    """Swap a list of categories for a case, unless the shot teaches the names of those fields."""
    listed = _listed_fields(scene, delivered)
    if len(listed) < MIN_LISTED_FIELDS and "teaches" not in scene:
        return
    if "teaches" not in scene:
        raise ValueError(f"{where} · «{', '.join(sorted(listed))}» repite categorías. Mostrá un caso, como "
                         "«Audi A3 2020» o «jueves 15:30», o explicá en teaches por qué se enseñan esos nombres")
    require(scene, ("teaches",), where)
    if len(listed) < MIN_LISTED_FIELDS or any(
            not delivered(element) for element in _labels(scene) if set(_words(element["value"])) & FIELD_NAMES):
        raise ValueError(f"{where} · si se enseñan los nombres de los campos, conservá sus rótulos en la entrega")


def _publication(scene, where, cases, require):
    """The new publication answers an inquiry that already existed somewhere else."""
    publishes = scene["publishes"]
    require(publishes, ("publication", "case", "title"), f"{where} · publicación nueva")
    case = cases.get(" ".join(_words(publishes["case"])))
    if case is None:
        raise ValueError(f"{where} · la publicación sale antes que la consulta «{publishes['case']}» que la inspira. "
                         "Mostrá primero la consulta")
    name = " ".join(_words(publishes["publication"]))
    if name in case["under"]:
        raise ValueError(f"{where} · «{publishes['publication']}» no pudo recibir la consulta que la inspiró. "
                         "Poné ese comentario en una publicación anterior y distinguí las dos")
    title = set(_words(publishes["title"]))
    if any(title <= message for message in case["messages"]):
        raise ValueError(f"{where} · el título repite la consulta. Mostrá en qué se transforma o a quién más le sirve")
    return name


def _follow(scene, exchange, where, cases, published, require, delivered):
    """Add one step of the inquiry to its case."""
    require(exchange, ("case", "origin", "sender", "receiver"), f"{where} · consulta")
    channel = exchange.get("channel")
    if channel not in CHANNELS:
        raise ValueError(f"{where} · elegí un canal entre {', '.join(CHANNELS)}")
    if exchange["origin"] == EXAMPLE:
        require(exchange, ("identified",), f"{where} · contá cómo se reconoce que es un ejemplo")
    elif exchange["origin"] == DOCUMENTED:
        require(exchange, ("source",), f"{where} · citá la fuente autorizada")
    else:
        raise ValueError(f"{where} · indicá si la consulta es un {EXAMPLE} o un caso {DOCUMENTED}")
    name = " ".join(_words(exchange["case"]))
    case = cases.setdefault(name, {"channel": channel, "origin": exchange["origin"], "facts": {}, "when": "", "under": set(),
                                   "early": set(), "messages": []})
    if exchange["origin"] != case["origin"]:
        raise ValueError(f"{where} · el mismo caso no puede ser ejemplo y documentado")
    if channel != case["channel"]:
        if "handoff" not in exchange:
            raise ValueError(f"{where} · la consulta salta de {case['channel']} a {channel}. "
                             "Seguí en el mismo canal o mostrá en handoff cómo se pasa de uno a otro")
        require(exchange, ("handoff",), where)
        case["channel"] = channel
    if channel == COMMENT:
        require(exchange, ("under",), f"{where} · indicá en qué publicación está el comentario")
        under = " ".join(_words(exchange["under"]))
        case["under"].add(under)
        if under not in published:
            case["early"].add(under)
    case["messages"] += [set(_words(element["value"])) for element in scene["text"]
                         if element["source"] == "mensaje" and delivered(element)]
    when = exchange.get("when", case["when"])
    if when and (not isinstance(when, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", when)):
        raise ValueError(f"{where} · escribí when como 2026-03-05 15:30")
    if when < case["when"]:
        raise ValueError(f"{where} · la respuesta queda antes que la consulta. Ordená los horarios")
    case["when"] = when
    asks = exchange.get("asks", [])
    if not isinstance(asks, list) or not all(isinstance(item, str) and _words(item) for item in asks):
        raise ValueError(f"{where} · en asks anotá los datos que se piden")
    repeated = [item for item in asks if " ".join(_words(item)) in case["facts"]]
    if repeated:
        raise ValueError(f"{where} · se vuelve a pedir {', '.join(repeated)} y ya está a la vista")
    for fact, value in _known(exchange.get("gives", {}), where).items():
        previous = case["facts"].setdefault(fact, value)
        if _words(previous) != _words(value):
            raise ValueError(f"{where} · {fact} cambia de «{previous}» a «{value}» en el mismo caso")


def check_exchanges(scenes, require, delivered, *, mandatory):
    """Follow each case in story order. A message without its case is caught before the voice is closed."""
    cases, published = {}, set()
    for index, scene in enumerate(scenes, 1):
        where = f"escena {index}"
        exchange = scene.get("exchange")
        if exchange is not None:
            _follow(scene, exchange, where, cases, published, require, delivered)
        elif mandatory and any(element["source"] == "mensaje" and delivered(element) for element in scene["text"]):
            raise ValueError(f"{where} · hay un mensaje en pantalla. Indicá en exchange el caso, el canal y los datos")
        if "publishes" in scene:
            published.add(_publication(scene, where, cases, require))
    for case in cases.values():
        early = case["early"] & published
        if early:
            raise ValueError(f"Hay un comentario en «{early.pop()}» antes de que se publique. Ordená las dos publicaciones")
