"""Build the offline gallery using the profile catalog as the sole record of approvals."""

import base64
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from html import escape

source = Path(__file__).resolve().parent
library = source.parents[1]
catalog = json.loads((library / "catalogo.json").read_text())["assets"]


def embed(file, mime="image/webp"):
    """Use relative stills. Local fonts and downloadable media require data URLs on file origins."""
    relative = file.resolve().relative_to(library).as_posix()
    assert file.is_file() and not file.is_symlink(), file
    if mime in {"font/ttf", "audio/wav", "video/mp4"}:
        return "data:" + mime + ";base64," + base64.b64encode(file.read_bytes()).decode("ascii")
    return relative


categories = defaultdict(list)
for code, entry in catalog.items():
    for field, digest in (("model", "sha256"), ("preview", "preview_sha256")):
        file = library / entry[field]
        assert hashlib.sha256(file.read_bytes()).hexdigest() == entry[digest], file
    if entry["category"] != "Robot":
        categories[entry["category"]].append((code, entry))
assert catalog["B3"]["status"] == catalog["B3-cara"]["status"] == "aprobado"
panels = []
for index, (category, options) in enumerate(categories.items(), 1):
    section = {
        "WhatsApp": "redes",
        "Tipografía": "letras",
        "Pregunta": "piezas",
        "Auto": "auto",
        "Hora": "cierre",
    }.get(category, "grupo-" + str(index))
    panels.append(
        f'<fieldset id="{section}" class="options items-{len(options)}"><legend><small>{index:02d}</small>{category}</legend><div class="lineup">'
    )
    for code, entry in options:
        role = {"T1": " · énfasis", "T3": " · datos", "T4": " · base", "E2": " · se convierte en avión"}.get(code, "")
        checked = " checked" if entry["status"] == "aprobado" else ""
        name = escape(entry["title"] + role)
        image = embed(library / entry["preview"])
        panels.append(
            f'<label><input type=checkbox name="opcion" value="{code}" data-name="{category} {code} · {name}"{checked}><img loading=lazy alt="" src="{image}"><span><b>{code}</b>{name}</span></label>'
        )
    panels.append("</div></fieldset>")
playlist = json.loads((library / "escenas/tomas.json").read_text())
assert playlist and len({take["id"] for take in playlist}) == len(playlist)
cues = json.loads((library / "sonidos/gestos.json").read_text())
assert set(cues) == {take["id"] for take in playlist if take["audio"]}
for cue in cues.values():
    for sound in [cue["pista"], *cue["efectos"]]:
        soundfile = (library / sound["archivo"]).resolve()
        assert soundfile.is_relative_to(library) and soundfile.suffix == ".wav"
        assert hashlib.sha256(soundfile.read_bytes()).hexdigest() == sound["sha256"], soundfile
options = []
for take in playlist:
    model = library / take["model"]
    assert hashlib.sha256(model.read_bytes()).hexdigest() == take["sha256"], model
    assert all(catalog[key]["status"] == "aprobado" for key in take["assets"]), model
    duration = f"{take['frames'] / take['fps']:.2f}".replace(".", ",") + " s"
    time = " · ".join([duration, "Con sonido" if take["audio"] else "Sin sonido", ", ".join(take["assets"])])
    data = {
        "description": take["description"],
        "timing": time,
        "model": take["model"],
        "wav": embed(library / cues[take["id"]]["pista"]["archivo"], "audio/wav") if take["audio"] else "",
        "poster": embed(library / take["poster"]),
        "movie": embed(library / take["preview"], "video/mp4"),
    }
    attrs = " ".join(f'data-{name}="{escape(value)}"' for name, value in data.items())
    options.append(f'<option value="{escape(take["id"])}" {attrs}>{escape(take["title"])}</option>')
html = (source / "plantilla.html").read_text()
for key, value in [
    ("FUENTE", embed(library / "fuentes/bricolagegrotesque-3d.ttf", "font/ttf")),
    ("PORTADA", embed(library / catalog["B3"]["preview"])),
    ("DEMO", embed(library / "vistas/medianoche-giro.mp4", "video/mp4")),
    ("B3", escape(catalog["B3"]["model"])),
    ("TOTAL", str(len(playlist))),
    ("LISTA", "".join(options)),
    ("FAMILIAS", "\n".join(panels)),
]:
    html = html.replace("@@" + key + "@@", value)
# Random byte sequences in base64 cannot indicate a directory reference.
markup = re.sub(r"data:[^,]+;base64,[A-Za-z0-9+/=]+", "", html)
assert "@@" not in markup and not re.search(r"(?:v\d+/|/home/|/tmp/|3 Edited/)", markup)
(library / "muestrario.html").write_text(html)
