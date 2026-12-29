"""Investigación «Enseñar con intriga en 45 segundos»: valida report.md y study.json y genera index.html.

report.md tiene el texto y study.json, los datos: fuentes, videos analizados, respuestas, las dos reescrituras y las
líneas de tiempo. En el texto, [así][kang] cita la fuente con ese id, [[A · media]] es el nivel de evidencia y
@@sources pone una tabla de los datos. Para sumar evidencia, editá esos dos archivos y corré este script. Con --check
no escribe: sale con 1 si hay errores o si la página quedó vieja.
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
from statistics import median

STUDY_FOLDER = os.path.dirname(os.path.abspath(__file__))
STUDY_PATH = os.path.join(STUDY_FOLDER, "study.json")
REPORT_PATH = os.path.join(STUDY_FOLDER, "report.md")
PAGE_PATH = os.path.join(STUDY_FOLDER, "index.html")
TEMPLATE_PATH = os.path.join(STUDY_FOLDER, "template.html")

PERFORMANCES = {"high": "Alto", "low": "Bajo"}
REQUIRED_SOURCE_FIELDS = ("id", "author", "published", "url", "kind", "reading", "supports")
REWRITE_COLUMNS = {"seconds": "Segundo", "says": "Qué dice la voz", "delivery": "Cómo lo dice", "shows": "Qué se ve",
                   "light_and_camera": "Luz y cámara", "on_screen_text": "Texto en pantalla",
                   "sound": "Música y sonido", "open_question": "Qué queda abierto"}
VIDEO_COLUMNS = ("Video", "Primer cuadro", "Preguntas: abre→responde", "Mayor tramo sin pregunta",
                 "Pista y por dónde llega", "Imagen frente a la voz", "Luz y color", "Qué se aprende",
                 "Ritmo, volumen y pausas")
OBSERVED_FIELDS = ("first_frame", "questions", "longest_gap", "clue", "image_vs_voice", "light", "lesson")
AXIS_SECONDS = (0, 10, 20, 30, 40)

CITATION = re.compile(r"\[([^\]]+)\]\[([\w-]+)\]")
# An address may contain parentheses, like the one of Mital (2011)
LINK = re.compile(r"\[([^\]]+)\]\(((?:[^\s()]|\([^\s()]*\))+)\)")
EVIDENCE = re.compile(r"\[\[(.+?)\]\]")
EVIDENCE_LEVEL = re.compile(r"[ABCD] · (alta|media|baja)")
TABLE_MARK = re.compile(r"^@@([\w-]+)$", re.MULTILINE)
HEADING = re.compile(r"(#{2,3}) (.+?)(?: \{#([\w-]+)\})?$")
ORDERED_ITEM, BULLET_ITEM = re.compile(r"(\d+)\. "), re.compile(r"- ")

escape = html.escape


def load_study():
    with open(STUDY_PATH, encoding="utf-8") as study_file:
        return json.load(study_file)


def load_report():
    with open(REPORT_PATH, encoding="utf-8") as report_file:
        return report_file.read()


def is_iso_date(text):
    try:
        return datetime.date.fromisoformat(text).isoformat() == text
    except (TypeError, ValueError):
        return False


def repeated(values):
    return sorted({value for value in values if values.count(value) > 1})


def validate_report(report, study):
    problems = []
    source_ids = {source.get("id") for source in study["sources"]}
    for text, source_id in CITATION.findall(report):
        if source_id not in source_ids:
            problems.append(f"report.md: «{text}» cita «{source_id}», que no está en sources")
    for name in TABLE_MARK.findall(report):
        if name not in TABLES:
            problems.append(f"report.md: la tabla @@{name} no existe; hay {', '.join(TABLES)}")
    for label in EVIDENCE.findall(report):
        if not EVIDENCE_LEVEL.match(label):
            problems.append(f"report.md: «{label}» no es un nivel de evidencia, como «A · media»")
    anchors = {heading[3] for heading in map(HEADING.match, report.splitlines()) if heading}
    for section in study["sections"]:
        if section["id"] not in anchors:
            problems.append(f"report.md: falta el título con {{#{section['id']}}}, que está en el menú")
    return problems


def cut_figures(study):
    """Median cuts per minute. A video that could not be measured is left out, while a measured zero counts."""
    measured, missing = {"high": [], "low": []}, 0
    more = less = 0
    for channel in study["channels"]:
        own = {"high": [], "low": []}
        for video in channel["videos"]:
            if video["cuts_per_minute"] is None:
                missing += 1
            elif video["performance"] in own:
                own[video["performance"]].append(video["cuts_per_minute"])
        for group, values in own.items():
            measured[group] += values
        if own["high"] and own["low"]:
            high, low = median(own["high"]), median(own["low"])
            more, less = more + (high > low), less + (high < low)
    return {"high": (len(measured["high"]), round(median(measured["high"]), 2)),
            "low": (len(measured["low"]), round(median(measured["low"]), 2)),
            "missing": missing, "more": more, "less": less}


def cut_sentences(study):
    """What the report has to say about cuts, so that the text cannot drift from the data."""
    figures = cut_figures(study)
    (high_count, high), (low_count, low) = figures["high"], figures["low"]
    return (f"{str(high).replace('.', ',')} cortes por minuto en {high_count} videos que rindieron bien y de "
            f"{str(low).replace('.', ',')} en {low_count} de los otros",
            f"Faltan {figures['missing']} que no se pudieron medir",
            f"De {figures['more'] + figures['less']} canales comparables, {figures['more']} cortan más en sus mejores "
            f"videos y {figures['less']} cortan menos")


def validate(study, report):
    """List of problems (empty when everything is right)."""
    problems = []
    for source in study["sources"]:
        name = source.get("id") or source.get("author") or "fuente sin nombre"
        missing = [field for field in REQUIRED_SOURCE_FIELDS if not source.get(field)]
        if missing:
            problems.append(f"fuente {name}: falta {', '.join(missing)}")
        if not source.get("url", "").startswith("https://"):
            problems.append(f"fuente {name}: el link tiene que empezar con https://")
    videos = [video for channel in study["channels"] for video in channel["videos"]]
    for kind, items in (("la fuente", study["sources"]), ("el video", videos)):
        ids = [item.get("id") for item in items]
        problems += [f"{kind} «{item_id}» está más de una vez" for item_id in repeated(ids)]
    for video in videos:
        if video["performance"] not in PERFORMANCES:
            problems.append(f"video {video['id']}: performance tiene que ser uno de {', '.join(PERFORMANCES)}")
        if not is_iso_date(video["published"]):
            problems.append(f"video {video['id']}: published va como AAAA-MM-DD")
    section_ids = {section["id"] for section in study["sections"]}
    for answer in study["questions"]:
        if answer["section"] not in section_ids:
            problems.append(f"«{answer['question']}»: la sección «{answer['section']}» no existe")
    for timeline in study["timelines"]:
        for question in timeline["questions"]:
            if not 0 <= question["opens"] < question["closes"] <= study["reel_seconds"]:
                problems.append(f"{timeline['name']}: «{question['text']}» tiene que abrir antes de cerrar")
    problems += [f"report.md: el dato de cortes no coincide con study.json; tiene que decir «{sentence}»"
                 for sentence in cut_sentences(study) if sentence not in report]
    return problems + validate_report(report, study)


def show_number(value, decimals=1):
    """Decimal comma and dot for thousands."""
    return f"{value:,.{decimals}f}".translate(str.maketrans(",.", ".,"))


def show_position(second, study):
    return f"{second / study['reel_seconds']:.2%}"


def render_inline(text, links):
    """Bold, links, citations and evidence labels of one line."""
    text = escape(text, quote=False)
    text = EVIDENCE.sub(r'<span class="evidence">\1</span>', text)
    text = CITATION.sub(lambda match: f'<a href="{escape(links[match[2]])}">{match[1]}</a>', text)
    text = LINK.sub(r'<a href="\2">\1</a>', text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)


def render_table(columns, rows, links):
    """On narrow screens each row is stacked with its column names. A row with a single cell is a group title."""
    size = "wide" if len(columns) > 4 else "medium" if len(columns) > 2 else ""
    head = "".join(f'<th role="columnheader" scope="col">{render_inline(column, links)}</th>' for column in columns)
    body = []
    for row in rows:
        if len(row) == 1:
            body.append(f'<tr role="row" class="group"><th role="rowheader" colspan="{len(columns)}">'
                        f'{render_inline(row[0], links)}</th></tr>')
            continue
        cells = "".join(f'<td role="cell" data-label="{escape(column)}"><span>{render_inline(cell, links)}</span></td>'
                        for column, cell in zip(columns, row, strict=True))
        body.append(f'<tr role="row">{cells}</tr>')
    return (f'<table role="table" class="{size}"><thead role="rowgroup"><tr role="row">{head}</tr></thead>'
            f'<tbody role="rowgroup">{"".join(body)}</tbody></table>')


def rewrite_table(version):
    return lambda study: (tuple(REWRITE_COLUMNS.values()),
                          [[row[field] for field in REWRITE_COLUMNS] for row in study["rewrites"][version]])


def sources_table(study):
    return (("Autor", "Año o fecha", "Tipo", "Qué leí", "Qué sostiene"),
            [(f"[{source['author']}]({source['url']})", source["published"], source["kind"], source["reading"],
              source["supports"]) for source in study["sources"]])


def questions_table(study):
    section_names = {section["id"]: section["name"] for section in study["sections"]}
    return (("Pregunta", "Respuesta corta", "Evidencia", "Dónde"),
            [(answer["question"], answer["answer"], answer["evidence"],
              f"[{section_names[answer['section']]}](#{answer['section']})") for answer in study["questions"]])


def videos_table(study):
    rows = []
    for channel in study["channels"]:
        rows.append((f"{channel['name']} — {channel['detail']} · {show_number(channel['subscribers'], 0)} "
                     f"suscriptores · mediana {show_number(channel['median_views'], 0)} vistas",))
        for video in channel["videos"]:
            published = datetime.date.fromisoformat(video["published"]).strftime("%d/%m/%Y")
            card = (f"**{PERFORMANCES[video['performance']]}** · [ver](https://www.youtube.com/shorts/{video['id']}) · "
                    f"{show_number(video['views'], 0)} vistas · {video['seconds']} s · {published}")
            cuts = ("cortes no medidos bien" if video["cuts_per_minute"] is None
                    else f"{show_number(video['cuts_per_minute'])} cortes/min")
            pause = (f"pausa {show_number(video['longest_pause'], 2)} s" if video["longest_pause"]
                     else "sin pausas de 0,3 s")
            rows.append((card, *(video[field] for field in OBSERVED_FIELDS),
                         f"{cuts} · {show_number(video['volume_spread_db'])} dB · {pause}"))
    return VIDEO_COLUMNS, rows


TABLES = {"animation-rewrite": rewrite_table("animation"), "on-camera-rewrite": rewrite_table("on_camera"),
          "sources": sources_table, "questions": questions_table, "videos": videos_table}


def lines_while(lines, start, belongs):
    end = start
    while end < len(lines) and belongs(lines[end]):
        end += 1
    return end


def render_body(report, study, links):
    """The part of Markdown that the report uses."""
    output, lines, index = [], report.splitlines(), 0
    while index < len(lines):
        line = lines[index]
        end = index + 1
        if not line.strip():
            pass
        elif heading := HEADING.match(line):
            level = len(heading[1])
            if level == 2:
                output.append(f'</section><section id="{heading[3]}">')
            output.append(f"<h{level}>{render_inline(heading[2], links)}</h{level}>")
        elif table := TABLE_MARK.match(line):
            output.append(render_table(*TABLES[table[1]](study), links))
        elif line.startswith(":::"):
            closing = lines.index(":::", index)
            content = render_body("\n".join(lines[index + 1:closing]), study, links)
            output.append(f'<div class="{line[3:]}">{content}</div>')
            end = closing + 1
        elif line.startswith("|"):
            end = lines_while(lines, index, lambda text: text.startswith("|"))
            cells = [[cell.strip() for cell in row.strip("|").split("|")] for row in lines[index:end]]
            output.append(render_table(cells[0], cells[2:], links))
        elif ordered := ORDERED_ITEM.match(line):
            end = lines_while(lines, index, ORDERED_ITEM.match)
            output.append(render_list("ol", ORDERED_ITEM, lines[index:end], links, first=ordered[1]))
        elif BULLET_ITEM.match(line):
            end = lines_while(lines, index, BULLET_ITEM.match)
            output.append(render_list("ul", BULLET_ITEM, lines[index:end], links))
        else:
            output.append(f"<p>{render_inline(line, links)}</p>")
        index = end
    return "\n".join(output)


def render_list(tag, marker, lines, links, first="1"):
    start = "" if first == "1" else f' start="{first}"'
    items = "".join(f"<li>{render_inline(marker.sub('', line, count=1), links)}</li>" for line in lines)
    return f"<{tag}{start}>{items}</{tag}>"


def render_timelines(study):
    """In which seconds of each version there is an open question."""
    groups = []
    for timeline in study["timelines"]:
        rest = show_position(timeline["rest_from"], study)
        rows = []
        for question in timeline["questions"]:
            text = escape(question["text"])
            when = f"{show_number(question['opens'])}–{show_number(question['closes'])}"
            when += "" if question["answered"] else " · sin respuesta"
            state = "" if question["answered"] else " unanswered"
            width = show_position(question["closes"] - question["opens"], study)
            rows.append(f'<div class="row"><span class="question">{text}</span><span class="track">'
                        f'<i class="gap" style="left:{rest}"></i><b class="bar{state}" '
                        f'style="left:{show_position(question["opens"], study)};width:{width}" '
                        f'title="{text} {when}"></b>'
                        f'</span><span class="when">{when}</span></div>')
        groups.append(f'<div class="timeline"><h3>{escape(timeline["name"])}</h3>{"".join(rows)}'
                      f'<div class="row rest"><span class="question"></span><span class="track">'
                      f'<em style="left:{rest}">{escape(timeline["rest_label"])}</em></span>'
                      f'<span class="when"></span></div></div>')
    marks = "".join(f'<span style="left:{show_position(second, study)}">{second}</span>' for second in AXIS_SECONDS)
    return (f'{"".join(groups)}<div class="row axis"><span class="question">segundos</span>'
            f'<span class="track">{marks}</span><span class="when"></span></div>')


def render(study, report):
    links = {source["id"]: source["url"] for source in study["sources"]}
    parts = {
        "TIMELINES": render_timelines(study),
        "NAV": "".join(f'<a href="#{section["id"]}">{escape(section["name"])}</a>' for section in study["sections"]),
        "BODY": render_body(report, study, links).removeprefix("</section>") + "</section>",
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
    study, report = load_study(), load_report()
    problems = validate(study, report)
    if problems:
        print("\n".join(f"ERROR: {problem}" for problem in problems), file=sys.stderr)
        return 1
    page = render(study, report)
    if arguments.check:
        with open(PAGE_PATH, encoding="utf-8") as page_file:
            if page_file.read() != page:
                print("ERROR: index.html quedó viejo; corré build.py sin --check", file=sys.stderr)
                return 1
        print("La investigación está al día.")
        return 0
    with open(PAGE_PATH, "w", encoding="utf-8", newline="\n") as page_file:
        page_file.write(page)
    print(f"index.html listo con {len(study['sources'])} fuentes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
