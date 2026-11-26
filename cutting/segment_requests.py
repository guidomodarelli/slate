"""Los tramos que se piden: por texto (primera y última palabra, buscadas en la transcripción) o por tiempos.

Por texto, Claude no escribe segundos a mano: «--tramo "¿Te imaginas" "artificial?"» busca esas palabras en la
transcripción del crudo. Mayúsculas, tildes y signos no importan. Si el texto aparece más de una vez (una toma
repetida), el error lista cada aparición con su tiempo y cómo elegir una: «¿Te imaginas [2]». El final se busca desde
el principio del tramo, así que «[2]» en el final cuenta desde ahí.
"""
import re
import unicodedata
from dataclasses import dataclass

from cut_settings import CONTEXT_WORDS, OCCURRENCE_PATTERN

OCCURRENCE = re.compile(OCCURRENCE_PATTERN)
NON_WORD = re.compile(r"[^\w]", re.UNICODE)
COMBINING_MARK = "Mn"


class RequestError(ValueError):
    """Un tramo pedido no se puede ubicar en la transcripción: el mensaje dice por qué y cómo arreglarlo."""


@dataclass(frozen=True)
class TextRequest:
    """Tramo por texto: desde estas palabras hasta estas otras (las dos incluidas)."""
    start_text: str
    end_text: str

    def describe(self):
        return f"«{self.start_text}» → «{self.end_text}»"

    def as_dict(self):
        return {"desde": self.start_text, "hasta": self.end_text}


@dataclass(frozen=True)
class TimeRequest:
    """Tramo por tiempos, en segundos del crudo (el respaldo, para lo que la transcripción no tiene)."""
    start: float
    end: float

    def describe(self):
        return f"{_decimal(self.start)} s → {_decimal(self.end)} s"

    def as_dict(self):
        return {"inicio": self.start, "fin": self.end}


@dataclass(frozen=True)
class ResolvedRequest:
    """Un tramo pedido, ubicado: por texto, los índices de su primera y su última palabra; por tiempos, None."""
    request: object
    first_index: int = None
    last_index: int = None


def _decimal(value):
    return f"{value:.2f}".replace(".", ",")


def normalize_token(text):
    """Para comparar: minúsculas, sin tildes y sin signos («¿Te» y «te» son lo mismo; «más» y «mas» también)."""
    decomposed = unicodedata.normalize("NFD", text.casefold())
    without_marks = "".join(character for character in decomposed if unicodedata.category(character) != COMBINING_MARK)
    return NON_WORD.sub("", without_marks)


def parse_query(text):
    """(palabras normalizadas, número de aparición o None). RequestError si no queda ninguna palabra."""
    match = OCCURRENCE.search(text)
    occurrence = int(match.group(1)) if match else None
    body = text[:match.start()] if match else text
    tokens = [token for token in (normalize_token(part) for part in body.split()) if token]
    if not tokens:
        raise RequestError(f"«{text}» no tiene ninguna palabra para buscar")
    if occurrence is not None and occurrence < 1:
        raise RequestError(f"en «{text}», la aparición se cuenta desde 1 ([1], [2]…)")
    return tokens, occurrence


def tokenize(words):
    """(palabras normalizadas, a qué palabra de la transcripción pertenece cada una). Se tokeniza igual que el pedido:
    el glosario junta un reemplazo con espacios en una sola palabra («la ella» → «la IA»), y así se encuentra con
    «la IA» igual que si fueran dos."""
    tokens, owners = [], []
    for index, word in enumerate(words):
        for part in word.text.split():
            token = normalize_token(part)
            if token:
                tokens.append(token)
                owners.append(index)
    return tokens, owners


def find_occurrences(word_tokens, tokens, from_index=0):
    """Índices donde empieza la secuencia de palabras tokens, desde from_index."""
    size = len(tokens)
    return [index for index in range(from_index, len(word_tokens) - size + 1) if word_tokens[index:index + size] == tokens]


def context(words, index, size=CONTEXT_WORDS):
    """Las palabras desde index, para mostrar dónde está cada aparición."""
    piece = " ".join(word.text for word in words[index:index + size])
    return f"{_decimal(words[index].start)} s «{piece}{'…' if index + size < len(words) else ''}»"


def _choose(words, word_tokens, owners, text, from_word, role):
    """(palabra donde empieza, palabra donde termina) de la aparición pedida, buscando desde la palabra from_word."""
    tokens, occurrence = parse_query(text)
    first_token = next((index for index, owner in enumerate(owners) if owner >= from_word), len(owners))
    found = [(owners[index], owners[index + len(tokens) - 1])
             for index in find_occurrences(word_tokens, tokens, first_token)]
    query = OCCURRENCE.sub("", text).strip()
    if not found:
        where = "en la transcripción" if role == "principio" else "después del principio del tramo"
        raise RequestError(f"«{query}» no aparece {where} (fijate cómo quedó escrito en el .txt del crudo; mayúsculas, "
                           "tildes y signos no importan)")
    if occurrence is None:
        if len(found) > 1 and role == "principio":
            options = "; ".join(f"[{number}] {context(words, first)}" for number, (first, _) in enumerate(found, start=1))
            raise RequestError(f"«{query}» aparece {len(found)} veces: {options}. Sumá palabras para que sea una sola "
                               f"o elegí la que va con «{query} [n]»")
        return found[0]
    if occurrence > len(found):
        raise RequestError(f"«{query}» aparece {len(found)} vez/veces {'' if role == 'principio' else 'desde el principio del tramo '}"
                           f"y pediste la [{occurrence}]")
    return found[occurrence - 1]


def resolve(words, request):
    """Ubica un tramo pedido en la transcripción. RequestError si no se encuentra o es ambiguo."""
    if isinstance(request, TimeRequest):
        if request.start < 0 or request.end <= request.start:
            raise RequestError(f"el tramo {request.describe()} no sirve: el inicio tiene que ser ≥ 0 y menor que el fin")
        return ResolvedRequest(request)
    word_tokens, owners = tokenize(words)
    first, _ = _choose(words, word_tokens, owners, request.start_text, 0, "principio")
    _, last = _choose(words, word_tokens, owners, request.end_text, first, "final")
    return ResolvedRequest(request, first, last)


def resolve_all(words, requests):
    """Todos los tramos, en el orden pedido. Junta los errores para mostrarlos de una vez."""
    resolved, problems = [], []
    for number, request in enumerate(requests, start=1):
        try:
            resolved.append(resolve(words, request))
        except RequestError as error:
            problems.append(f"tramo {number} ({request.describe()}): {error}")
    if problems:
        raise RequestError("\n".join(problems))
    return resolved
