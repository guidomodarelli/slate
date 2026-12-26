"""Build a self-contained review from the audited revisions and grouped findings."""
from collections import Counter
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
PRIORITIES = {1: "Primero", 2: "Después", 3: "Afinar"}
KINDS = {"Choque": "Contradicciones", "Brecha": "Controles faltantes", "Ambigüedad": "Ambigüedades"}


def source_link(reference, study):
    """Keep citations stable when a rule changes or a file disappears in the cleanup."""
    key, start, end = re.fullmatch(r"([A-Z]+)(\d+)(?:-(\d+))?", reference).groups()
    repo, path = study["files"][key].split("/", 1)
    revision = study["revisions"][repo]
    lines = f"L{start}-L{end}" if end else f"L{start}"
    label = f"{Path(path).name} · {start}" + (f"–{end}" if end else "")
    url = f"https://github.com/guidomodarelli/{repo}/blob/{revision}/{quote(path)}#{lines}"
    name = f"{repo}/{path} · {lines}"
    return (f'<a href="{escape(url)}" title="{escape(name)}" aria-label="{escape(name)}" '
            f'target="_blank" rel="noopener noreferrer">{escape(label)}</a>')


def finding(item, study):
    """Render a native disclosure. The finding and its evidence remain readable without scripting."""
    number = item["id"]
    title, short, detail, example, fix, method, kind, topic = (
        escape(item[key]) for key in ("title", "short", "detail", "example", "fix", "method", "kind", "topic"))
    priority = item["priority"]
    sources = "\n".join(source_link(ref, study) for ref in item["refs"])
    status = f'<p class="progress">{escape(item["status"])}</p>' if item.get("status") else ""
    stage = "Resuelto" if item.get("resolved") else "Parcial" if status else PRIORITIES[priority]
    return f"""<details class="finding" id="caso-{number}" data-kind="{kind}" data-priority="{priority}" data-topic="{topic}">
<summary><span class="num">{number:02}</span><span class="what"><small>{topic} · {kind}</small>{title}</span>
<span class="priority" data-stage="{stage}">{stage}</span><span class="toggle" aria-hidden="true"></span></summary>
<div class="evidence"><p class="short">{short}</p>
<p>{detail}</p><h4>Ejemplo</h4><p>{example}</p>
<div class="decision"><h4>Qué haría</h4><p>{fix}</p></div>{status}
<footer><h4>Cómo lo comprobé · {method}</h4><div class="sources">{sources}</div></footer></div>
</details>"""


def render():
    """Keep the overview counts and the filters in sync with the cases."""
    study = json.loads((ROOT / "study.json").read_text(encoding="utf-8"))
    items = study["items"]
    counts = Counter(item["kind"] for item in items)
    topics = sorted({item["topic"] for item in items})
    buttons = [f'<button type="button" data-filter="{kind}" aria-pressed="{str(kind == "Choque").lower()}">'
               f'{label} <b>{counts[kind]}</b></button>' for kind, label in KINDS.items()]
    buttons.append(f'<button type="button" data-filter="" aria-pressed="false">Todos <b>{len(items)}</b></button>')
    content = {
        "filters": "\n".join(buttons),
        "topics": "\n".join(f"<option>{escape(topic)}</option>" for topic in topics),
        "findings": "\n".join(finding(item, study) for item in items),
        "total": str(len(items)),
        "date": ".".join(reversed(study["date"].split("-"))),
        "revisions": " · ".join(f"{repo.upper()} {commit[:7]}" for repo, commit in study["revisions"].items()),
    }
    template = (ROOT / "report.template.html").read_text(encoding="utf-8")
    return re.sub(r"\{\{([a-z]+)\}\}", lambda match: content[match[1]], template)


if __name__ == "__main__":
    (ROOT / "index.html").write_text(render(), encoding="utf-8")
