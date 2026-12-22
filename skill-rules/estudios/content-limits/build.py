"""Investigación de límites de guiones e historias: valida sources.json y genera index.html.

sources.json es la única fuente. Para sumar evidencia, agregá una entrada en "sources" (o una afirmación a una que ya
está), ajustá la respuesta del tema si cambia, anotá el cambio en "log" y corré este script. Con --check no escribe:
sale con 1 si el JSON tiene errores o si la página quedó vieja.
"""
import argparse
import datetime
import html
import json
import os
import sys

STUDY_FOLDER = os.path.dirname(os.path.abspath(__file__))
RESEARCH_PATH = os.path.join(STUDY_FOLDER, "sources.json")
PAGE_PATH = os.path.join(STUDY_FOLDER, "index.html")
TEMPLATE_PATH = os.path.join(STUDY_FOLDER, "template.html")

KINDS = {"official": "Oficial", "law": "Ley", "measured": "Datos medidos", "study": "Estudio académico",
         "creator": "Opinión de creador", "press": "Prensa"}
STANCES = {"recommends": "Recomienda", "advises_against": "Desaconseja", "measures": "Midió", "states": "Dice"}
READINGS = {"read": "Leída en el original", "summary": "Leída en un resumen: falta abrir el original"}
REQUIRED_SOURCE_FIELDS = ("url", "title", "author", "audience", "published", "checked", "kind", "reading", "caveat")

escape = html.escape


def load_research(path=RESEARCH_PATH):
    with open(path, encoding="utf-8") as research_file:
        return json.load(research_file)


def is_iso_date(text):
    try:
        return datetime.date.fromisoformat(text).isoformat() == text
    except (TypeError, ValueError):
        return False


def is_publication_date(text):
    """Empty when unknown, only the year when the source says nothing else, or the full date."""
    return text == "" or (len(text) == 4 and text.isdigit()) or is_iso_date(text)


def validate(research):
    """List of problems (empty when everything is right)."""
    problems, seen_urls = [], set()
    topic_ids = {topic["id"] for topic in research["topics"]}
    for source in research["sources"]:
        url = source.get("url", "")
        name = url or source.get("title", "fuente sin nombre")
        missing = [field for field in REQUIRED_SOURCE_FIELDS if field not in source]
        if missing:
            problems.append(f"{name}: faltan {', '.join(missing)}")
            continue
        if not url.startswith("https://"):
            problems.append(f"{name}: el link tiene que empezar con https://")
        if url in seen_urls:
            problems.append(f"{name}: ya está; sumale la afirmación a la entrada que existe")
        seen_urls.add(url)
        if source["kind"] not in KINDS:
            problems.append(f"{name}: kind tiene que ser uno de {', '.join(KINDS)}")
        if source["reading"] not in READINGS:
            problems.append(f"{name}: reading tiene que ser uno de {', '.join(READINGS)}")
        if not is_iso_date(source["checked"]):
            problems.append(f"{name}: checked va como AAAA-MM-DD")
        if not is_publication_date(source["published"]):
            problems.append(f"{name}: published va como AAAA-MM-DD, solo el año, o vacío si no se sabe")
        if not source.get("claims"):
            problems.append(f"{name}: necesita al menos una afirmación en claims")
        for claim in source.get("claims", []):
            if claim.get("topic") not in topic_ids:
                problems.append(f"{name}: el tema «{claim.get('topic')}» no existe")
            if claim.get("stance") not in STANCES:
                problems.append(f"{name}: stance tiene que ser uno de {', '.join(STANCES)}")
            if not claim.get("text"):
                problems.append(f"{name}: hay una afirmación sin texto")
    return problems


def show_date(iso_date):
    if len(iso_date) == 4:
        return iso_date
    return datetime.date.fromisoformat(iso_date).strftime("%d/%m/%Y") if iso_date else "sin fecha"


def show_percent(value):
    return f"{value:+.1f} %".replace(".", ",").replace("-", "−")


def render_claim(source, claim):
    link = escape(claim.get("url") or source["url"])
    who = escape(source["author"]) + (f", {escape(source['audience'])}" if source["audience"] else "")
    pending = "" if source["reading"] == "read" else " Falta abrir el original."
    return (f'<li class="{claim["stance"]}"><b>{STANCES[claim["stance"]]}</b><div><p>{escape(claim["text"])}</p>'
            f'<small><a href="{link}">{who}</a> ({show_date(source["published"])}). {KINDS[source["kind"]]}. '
            f'{escape(source["caveat"])}{pending}</small></div></li>')


def render_topic(topic, sources):
    order = list(STANCES)
    claims = [(source, claim) for source in sources for claim in source["claims"] if claim["topic"] == topic["id"]]
    claims.sort(key=lambda pair: order.index(pair[1]["stance"]))
    rows = "".join(render_claim(source, claim) for source, claim in claims)
    return (f'<section id="{topic["id"]}"><h2>{escape(topic["answer"])}</h2>'
            f'<div class="verdict"><p><b>Regla que usamos.</b> {escape(topic["rule"])}</p>'
            f'<p><b>Qué no está probado.</b> {escape(topic["unproven"])}</p></div><ul class="claims">{rows}</ul></section>')


def render_chart(chart):
    largest = max(abs(bar["value"]) for bar in chart["bars"])
    rows = "".join(
        f'<div class="bar {"down" if bar["value"] < 0 else "up"}"><span>{escape(bar["label"])}</span>'
        f'<i><u style="width:{abs(bar["value"]) / largest * 100:.1f}%"></u></i>'
        f'<strong>{show_percent(bar["value"])}</strong></div>' for bar in chart["bars"])
    return (f'<figure><figcaption>{escape(chart["title"])}</figcaption>{rows}'
            f'<small>{escape(chart["note"])} <a href="{escape(chart["url"])}">Ver el estudio</a></small></figure>')


def render(research):
    sources = research["sources"]
    source_rows = "".join(
        f'<tr><td><a href="{escape(source["url"])}">{escape(source["title"])}</a><br>{escape(source["author"])}</td>'
        f'<td>{KINDS[source["kind"]]}</td><td>{show_date(source["published"])}</td>'
        f'<td>{show_date(source["checked"])}</td><td>{READINGS[source["reading"]]}</td></tr>'
        for source in sorted(sources, key=lambda source: (list(KINDS).index(source["kind"]), source["author"])))
    parts = {
        "UPDATED": show_date(max(entry["date"] for entry in research["log"])),
        "COUNT": str(len(sources)),
        "CHART": render_chart(research["chart"]),
        "NAV": "".join(f'<a href="#{topic["id"]}">{escape(topic["name"])}</a>' for topic in research["topics"]),
        "TOPICS": "".join(render_topic(topic, sources) for topic in research["topics"]),
        "OPEN": "".join(f"<li>{escape(question)}</li>" for question in research["open_questions"]),
        "DISCARDED": "".join(f"<li>{escape(item)}</li>" for item in research["discarded"]),
        "SOURCES": source_rows,
        "LOG": "".join(f'<li><b>{show_date(entry["date"])}.</b> {escape(entry["text"])}</li>'
                       for entry in sorted(research["log"], key=lambda entry: entry["date"], reverse=True)),
    }
    with open(TEMPLATE_PATH, encoding="utf-8") as template_file:
        page = template_file.read()
    for name, content in parts.items():
        page = page.replace("{{" + name + "}}", content)
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="revisa sin escribir")
    arguments = parser.parse_args()
    research = load_research()
    problems = validate(research)
    if problems:
        print("\n".join(f"ERROR: {problem}" for problem in problems), file=sys.stderr)
        return 1
    page = render(research)
    if arguments.check:
        with open(PAGE_PATH, encoding="utf-8") as page_file:
            if page_file.read() != page:
                print("ERROR: index.html quedó viejo; corré build.py sin --check", file=sys.stderr)
                return 1
        print("La investigación está al día.")
        return 0
    with open(PAGE_PATH, "w", encoding="utf-8", newline="\n") as page_file:
        page_file.write(page)
    print(f"index.html listo con {len(research['sources'])} fuentes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
