"""Resolve the working folders from Slate's single, versioned editing template."""
import json
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "plantillas" / "edicion.json"
FOLDERS = json.loads(TEMPLATE.read_text(encoding="utf-8"))
REVIEW_FILES = FOLDERS.pop("pruebas")


def folder_for(root, scope, role, *, create=False):
    """Resolve a purpose inside a known root. Reading a project never creates empty folders."""
    try:
        location = FOLDERS[scope][role]
    except KeyError as error:
        choices = ", ".join(FOLDERS.get(scope, FOLDERS))
        raise ValueError(f"Revisá la carpeta {scope}/{role} en plantillas/edicion.json. Opciones: {choices}.") from error
    base = Path(root)
    target = base / location
    if base.is_symlink() or target.resolve() != base.resolve() / location or not target.resolve().is_relative_to(base.resolve()):
        raise ValueError(f"La carpeta de {role} debe estar dentro de {base}. Revisá sus enlaces.")
    if create:
        target.mkdir(parents=True, exist_ok=True)
    return target
