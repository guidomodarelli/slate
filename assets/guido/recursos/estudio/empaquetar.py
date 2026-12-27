"""Empaquetar la biblioteca de modelos comprobada. Los informes privados y las pruebas quedan afuera."""

from hashlib import sha256
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

ROOT_FILES = {"muestrario.html", "catalogo.json", "fonts.json", "LEEME.txt"}
LIBRARY_TYPES = {
    "modelos": {".blend", ".txt"},
    "sonidos": {".wav", ".npy", ".json", ".dat"},
    "fuentes": {".ttf"},
    "licencias": {".txt"},
    "vistas": {".webp", ".mp4", ".jpg", ".png"},
    "escenas": {".mp4", ".webp", ".blend", ".json", ".wav", ".png", ".md"},
    "estudio": {".py", ".json", ".html", ".cjs"},
    "musica": {".wav", ".json", ".dat"},
}
IGNORED = {"pruebas", "cuadros", "__pycache__", "informe-modelos.json"}


def files_for_archive(root):
    """Fallar si aparece una dependencia sin inventariar o un enlace externo."""
    for file in sorted(root.rglob("*")):
        relative = file.relative_to(root)
        if IGNORED.intersection(relative.parts) or any(part.startswith(".") for part in relative.parts):
            continue
        if file.is_symlink():
            raise ValueError(f"Biblioteca 3D · Hay un enlace en {relative}. Incorporá el archivo original.")
        if not file.is_file() or file.suffix in {".pyc", ".zip"} or re.fullmatch(r"\.blend[0-9]+", file.suffix):
            continue
        if root.name == "fondos":
            recognized = file.suffix in {".blend", ".png", ".json", ".md", ".webp"}
        else:
            recognized = relative.as_posix() in ROOT_FILES or file.suffix in LIBRARY_TYPES.get(
                relative.parts[0], set()
            )
        if not recognized:
            raise ValueError(f"Biblioteca 3D · Revisá la inclusión de {relative} antes de distribuir.")
        yield relative


def pack(destination):
    """Crear un ZIP nuevo y contrastar cada archivo con su fuente antes de usarlo."""
    root = Path(__file__).resolve().parents[1]
    contents = list(files_for_archive(root))
    if not ROOT_FILES.issubset(relative.as_posix() for relative in contents):
        raise ValueError("Biblioteca 3D · Faltan el índice, las indicaciones o el muestrario.")
    root = root.parent
    contents = [Path("recursos") / relative for relative in contents]
    backgrounds = root / "fondos"
    if not backgrounds.is_dir() or backgrounds.is_symlink():
        raise ValueError("Biblioteca 3D · Faltan los fondos del perfil o son un enlace.")
    contents.extend(Path("fondos") / relative for relative in files_for_archive(backgrounds))
    with ZipFile(destination, "x", compression=ZIP_DEFLATED, compresslevel=5) as archive:
        for relative in contents:
            archive.write(root / relative, "medianoche/" + relative.as_posix())
    with ZipFile(destination) as archive:
        for relative in contents:
            if (
                sha256(archive.read("medianoche/" + relative.as_posix())).digest()
                != sha256((root / relative).read_bytes()).digest()
            ):
                raise ValueError(f"Biblioteca 3D · La copia de {relative} difiere de su fuente.")
    return len(contents)
