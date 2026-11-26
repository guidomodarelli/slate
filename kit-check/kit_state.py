"""Qué kit de Emi está instalado: su versión, la huella de los archivos que usa slate y los paquetes de su Python.

slate se apoya en partes del kit (doom.py, escala.py, ff.py, reel.py, transcribir.py y el instalador). El kit se
actualiza solo y reemplaza esas partes, así que la versión con la que se probó slate queda anotada en
kit-check/tested_kit.json, con la huella de cada archivo y qué revisar de slate si cambia.
"""
import glob
import hashlib
import json
import os
import re
from dataclasses import dataclass

KIT_HOME = os.path.join(os.path.expanduser("~"), "editar-con-ia")
INSTALLED_MARKER = ".instalado"                 # lo escribe el instalador del kit: «version=2.7.4 (2026-11-23)»
VERSION_KEY = "version"
WORK_FOLDER_KEY = "kit"                         # «kit=C:\Users\…\Editar con IA»: la carpeta de trabajo
KIT_HOME_PREFIX = "~/editar-con-ia/"            # en tested_kit.json, las rutas del kit empiezan así
SITE_PACKAGES_PATTERNS = ("python/Lib/site-packages", "python/lib/python*/site-packages")   # Windows / Mac y Linux
DIST_INFO_PATTERN = re.compile(r"^(?P<name>.+?)-(?P<version>[^-]+)\.dist-info$")
TESTED_FIELDS = ("version", "tested_on", "files", "packages")


@dataclass
class Change:
    """Algo del kit instalado que no es como cuando se probó slate."""
    what: str          # el archivo o el paquete
    detail: str        # qué cambió
    review: str        # qué revisar de slate


def installed_version(kit_home=KIT_HOME):
    """La versión del kit instalado («2.7.4»), o None si el kit no está instalado en esta compu."""
    path = os.path.join(kit_home, INSTALLED_MARKER)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as marker:
        for line in marker:
            key, _, value = line.strip().partition("=")
            if key == VERSION_KEY and value:
                return value.split(" ")[0]
    return None


def installed_work_folder(kit_home=KIT_HOME):
    """La carpeta de trabajo donde se instaló el kit (la que tiene instalador/), según .instalado; None si no está.

    Sirve para correr el chequeo desde un worktree o un clon, que no tienen instalador/ (git lo ignora)."""
    path = os.path.join(kit_home, INSTALLED_MARKER)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as marker:
        for line in marker:
            key, _, value = line.strip().partition("=")
            if key == WORK_FOLDER_KEY and value and os.path.isdir(value):
                return value
    return None


def resolve(relative_path, kit_home=KIT_HOME, work_folder=None):
    """La ruta real de una entrada de tested_kit.json: «~/editar-con-ia/…» es del kit; lo demás, de la carpeta."""
    if relative_path.startswith(KIT_HOME_PREFIX):
        return os.path.join(kit_home, *relative_path[len(KIT_HOME_PREFIX):].split("/"))
    return os.path.join(work_folder or os.getcwd(), *relative_path.split("/"))


def fingerprint(path):
    """sha256 del archivo con los finales de línea pasados a LF: la misma huella en Windows, Mac y Linux."""
    with open(path, "rb") as source:     # los archivos del kit que se siguen son scripts chicos
        return hashlib.sha256(source.read().replace(b"\r\n", b"\n")).hexdigest()


def installed_packages(kit_home=KIT_HOME):
    """Versión de cada paquete del Python del kit, leída de sus carpetas .dist-info (sin importarlos)."""
    versions = {}
    for pattern in SITE_PACKAGES_PATTERNS:
        for site_packages in glob.glob(os.path.join(kit_home, pattern)):
            for entry in os.listdir(site_packages):
                match = DIST_INFO_PATTERN.match(entry)
                if match:
                    versions[_normalize_package(match["name"])] = match["version"]
    return versions


def _normalize_package(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def load_tested(path):
    with open(path, encoding="utf-8") as tested_file:
        tested = json.load(tested_file)
    missing = [field for field in TESTED_FIELDS if field not in tested]
    if missing:
        raise ValueError(f"{os.path.basename(path)}: faltan {', '.join(missing)}")
    return tested


def changes_since_tested(tested, kit_home=KIT_HOME, work_folder=None):
    """Lo que cambió desde la versión probada: archivos con otra huella o que ya no están, y paquetes con otra versión."""
    changes = []
    for relative_path, entry in tested["files"].items():
        path = resolve(relative_path, kit_home, work_folder)
        if not os.path.exists(path):
            changes.append(Change(relative_path, "ya no está", entry["review"]))
        elif fingerprint(path) != entry["sha256"]:
            changes.append(Change(relative_path, "cambió", entry["review"]))
    packages = installed_packages(kit_home)
    for name, entry in tested["packages"].items():
        current = packages.get(_normalize_package(name))
        if current != entry["version"]:
            detail = f"{entry['version']} → {current}" if current else f"{entry['version']} → no está"
            changes.append(Change(name, detail, entry["review"]))
    return changes


def record_current(tested, today, kit_home=KIT_HOME, work_folder=None):
    """tested_kit.json con la versión, las huellas y los paquetes de hoy (conserva qué revisar de cada uno)."""
    version = installed_version(kit_home)
    if version is None:
        raise ValueError(f"no encontré el kit instalado en «{kit_home}» ({INSTALLED_MARKER})")
    packages = installed_packages(kit_home)
    updated = dict(tested, version=version, tested_on=today)
    updated["files"] = {}
    for relative_path, entry in tested["files"].items():
        path = resolve(relative_path, kit_home, work_folder)
        if not os.path.exists(path):
            raise ValueError(f"«{relative_path}» ya no está en el kit: sacalo de tested_kit.json o revisá qué lo reemplazó")
        updated["files"][relative_path] = dict(entry, sha256=fingerprint(path))
    updated["packages"] = {}
    for name, entry in tested["packages"].items():
        current = packages.get(_normalize_package(name))
        if current is None:
            raise ValueError(f"el paquete «{name}» ya no está en el Python del kit")
        updated["packages"][name] = dict(entry, version=current)
    return updated
