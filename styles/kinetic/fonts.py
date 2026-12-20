"""Dónde está cada fuente del estilo en Windows, Mac y Linux.

El estilo usa Arial Bold (lo que se dice), Arial Black (la palabra fuerte), Times (los conectores), Segoe UI (la
interfaz tipo Instagram), Consolas (la pantalla «analizando») y Segoe UI Emoji (la bio). Cada papel tiene una lista
de archivos posibles, en orden: el nombre de Windows, el de Mac y, en Linux, el de las fuentes de Microsoft o una
equivalente con las mismas medidas (Liberation). Se busca primero en KINETIC_FONTS_DIR (una o varias carpetas,
separadas por «;» en Windows y por «:» en Mac y Linux), después en las carpetas de fuentes del sistema. Si falta alguna, el error dice cuál,
qué archivos se buscaron y dónde, y cómo arreglarlo.

En Windows sale exactamente lo de siempre (C:/Windows/Fonts). En Mac y Linux la búsqueda está probada con carpetas de
prueba, no renderizando un reel entero: mirá los cuadros la primera vez (Segoe UI y los emojis a color no vienen en
Mac; se usan Arial y Apple Color Emoji).
"""
from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path, PureWindowsPath
import sys
from functools import lru_cache

from PIL import ImageFont

FONTS_FOLDER_VARIABLE = "KINETIC_FONTS_DIR"

# papel → (nombre para el mensaje de error, archivos posibles en orden de preferencia)
FONT_ROLES = {
    "grotesk": ("Arial Bold", ("arialbd.ttf", "Arial Bold.ttf", "Arial_Bold.ttf", "LiberationSans-Bold.ttf")),
    "heavy": ("Arial Black", ("ariblk.ttf", "Arial Black.ttf", "Arial_Black.ttf")),
    "serif": ("Times New Roman", ("times.ttf", "Times New Roman.ttf", "Times_New_Roman.ttf",
                                  "LiberationSerif-Regular.ttf")),
    "ui": ("Segoe UI", ("segoeui.ttf", "Arial.ttf", "arial.ttf", "LiberationSans-Regular.ttf")),
    "ui_bold": ("Segoe UI Bold", ("segoeuib.ttf", "Arial Bold.ttf", "arialbd.ttf", "LiberationSans-Bold.ttf")),
    "ui_semibold": ("Segoe UI Semibold", ("seguisb.ttf", "Arial Bold.ttf", "arialbd.ttf", "LiberationSans-Bold.ttf")),
    "mono": ("Consolas", ("consola.ttf", "Menlo.ttc", "Courier New.ttf", "LiberationMono-Regular.ttf",
                          "DejaVuSansMono.ttf")),
    # Apple Color Emoji y NotoColorEmoji son de mapa de bits: typography.load_emoji_font las dibuja en un tamaño
    # que traen y escala el glifo (FreeType no las abre en cualquier tamaño).
    "emoji": ("Segoe UI Emoji", ("seguiemj.ttf", "Apple Color Emoji.ttc", "NotoColorEmoji.ttf")),
}

class FontNotFoundError(RuntimeError):
    """Falta una fuente del estilo en esta compu."""


def system_font_folders(platform=None):
    """Las carpetas de fuentes del sistema, en orden, y si hay que buscar adentro de las subcarpetas (Linux)."""
    platform = platform or sys.platform
    home = os.path.expanduser("~")
    if platform.startswith("win"):
        windows = os.environ.get("WINDIR", "C:/Windows")
        local = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
        return [(os.path.join(windows, "Fonts"), False), (os.path.join(local, "Microsoft", "Windows", "Fonts"), False)]
    if platform == "darwin":
        return [(folder, False) for folder in ("/System/Library/Fonts/Supplemental", "/System/Library/Fonts",
                                               "/Library/Fonts", os.path.join(home, "Library", "Fonts"))]
    return [(folder, True) for folder in (os.path.join(home, ".local", "share", "fonts"), os.path.join(home, ".fonts"),
                                          "/usr/local/share/fonts", "/usr/share/fonts")]


def _configured_folders(extra_folders):
    """Las carpetas que se piden a mano (extra_folders y KINETIC_FONTS_DIR): mandan sobre las del sistema."""
    configured = [folder for folder in os.environ.get(FONTS_FOLDER_VARIABLE, "").split(os.pathsep) if folder]
    return [(folder, True) for folder in list(extra_folders) + configured]


def _find_in(folder, filename, recursive):
    if not os.path.isdir(folder):
        return None
    wanted = filename.casefold()
    if not recursive:
        for name in sorted(os.listdir(folder)):
            if name.casefold() == wanted:
                return os.path.join(folder, name)
        return None
    for current, folders, names in os.walk(folder):
        folders.sort()
        for name in sorted(names):
            if name.casefold() == wanted:
                return os.path.join(current, name)
    return None


def find_font(role, extra_folders=(), platform=None):
    """La ruta de la fuente de ese papel (grotesk, heavy, serif, ui, ui_bold, ui_semibold, mono, emoji)."""
    if role not in FONT_ROLES:
        raise ValueError(f"fonts.find_font: papel «{role}» desconocido; usá uno de {', '.join(FONT_ROLES)}")
    display, candidates = FONT_ROLES[role]
    configured, system = _configured_folders(extra_folders), system_font_folders(platform)
    # Primero cada carpeta pedida a mano, con cualquiera de los nombres posibles: si ahí está Liberation, gana aunque
    # el sistema tenga Arial. Después, las del sistema por orden de preferencia de los nombres.
    for folder, recursive in configured:
        for filename in candidates:
            found = _find_in(folder, filename, recursive)
            if found:
                return found
    for filename in candidates:
        for folder, recursive in system:
            found = _find_in(folder, filename, recursive)
            if found:
                return found
    looked_in = ", ".join(folder for folder, _ in configured + system)
    raise FontNotFoundError(
        f"fonts.find_font: falta la fuente {display} (papel «{role}»). Busqué {', '.join(candidates)} en {looked_in}. "
        f"Instalala (en Linux, el paquete de fuentes de Microsoft o Liberation) o poné la carpeta donde está en "
        f"{FONTS_FOLDER_VARIABLE}.")


BRAND_ROLES = {"heavy", "grotesk", "serif"}
REQUIRED_ROLES = {"heavy", "grotesk"}
BRAND_MANIFEST = "fonts.json"
_brand = ContextVar("kinetic_brand_fonts", default={})


def _brand_file(folder, role, name):
    """Only a bare filename may fall back to the configured system font search."""
    if not isinstance(name, str) or not name.strip() or "\0" in name:
        raise ValueError(f"fonts.json: indicá un archivo de fuente para «{role}».")
    relative = PureWindowsPath(name)
    if relative.anchor or ".." in relative.parts or relative.suffix.lower() not in {".ttf", ".otf"}:
        raise ValueError(f"fonts.json: «{role}» necesita un nombre o una ruta relativa .ttf o .otf dentro de la marca.")
    path = folder.joinpath(*relative.parts).resolve()
    if not path.is_relative_to(folder):
        raise ValueError(f"fonts.json: la fuente «{role}» debe estar dentro de la carpeta de la marca.")
    if not path.exists() and name == relative.name:
        for directory, recursive in _configured_folders(()) + system_font_folders():
            found = _find_in(directory, name, recursive)
            if found:
                path = Path(found).resolve()
                break
    try:
        ImageFont.FreeTypeFont(str(path), 48)
    except (OSError, ValueError) as error:
        raise ValueError(f"fonts.json: no pude abrir «{name}» para «{role}». Revisá el archivo o instalá la fuente.") from error
    return str(path)


def load_brand_fonts(folder):
    """Resolve a brand's optional manifest once, before sizing any of its words."""
    if folder is None:
        return {}
    folder = Path(folder).resolve()
    manifest = folder / BRAND_MANIFEST
    try:
        mapping = json.loads(manifest.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise ValueError(f"No pude leer {manifest}. Revisá los permisos y el formato JSON.") from error
    if not isinstance(mapping, dict) or not REQUIRED_ROLES <= mapping.keys() <= BRAND_ROLES:
        raise ValueError("fonts.json: indicá heavy y grotesk. El único papel opcional es serif.")
    return {role: _brand_file(folder, role, name) for role, name in mapping.items()}


def current_brand_fonts():
    """Return a picklable snapshot for spawned rendering processes."""
    return {role: path for role, (path, _) in _brand.get().items()}


def _selection(mapping):
    # User-supplied files can change between edits without changing their name.
    return {role: (path, object()) for role, path in (mapping or {}).items()}


def set_brand_fonts(mapping):
    """Install the parent process's resolved paths in a fresh rendering worker."""
    _brand.set(_selection(mapping))


@contextmanager
def use_brand_fonts(mapping):
    """Scope one resolved font selection to an edit, including nested previews."""
    token = _brand.set(_selection(mapping))
    try:
        yield
    finally:
        _brand.reset(token)


@lru_cache(maxsize=None)
def _default_font(role):
    return find_font(role)


def resolve(font):
    """Resolve role names in the active edit while preserving explicit paths."""
    return font_identity(font)[0]


def font_identity(font):
    """Scope each brand file to one render, keeping the system font cache shared."""
    if font not in FONT_ROLES:
        return font, None
    return _brand.get().get(font) or (_default_font(font), None)


resolve.cache_clear = _default_font.cache_clear
