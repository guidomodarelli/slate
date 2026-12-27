"""Resolve a project's Blender shots and check personal approvals before rendering and at delivery."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from folder_layout import folder_for
from reel_contracts import EDITED_FOLDER
from script_lint.evidence import explained

SHOT_FIELD = "blender"
DEMONSTRATION_FIELD = "demostracion"
CATALOG_FILE = "catalogo.json"
ROBOT_CATEGORY = "Robot"
NAMED_MODELS = {"whatsapp": "WhatsApp", "instagram": "Instagram", "facebook": "Facebook",
                "robotito": ROBOT_CATEGORY, "robot": ROBOT_CATEGORY, "cronómetro": "Hora"}
UNSUPPORTED_ART = ("objeto pixel", "robotito de la escena pixel", "robotito profe", "robotito que saluda",
                   "robotito que corre", "barra de xp y «level up!»", "engranajes que giran",
                   "globo de chat con el pedido", "botón «seguir» con manito")


def _shot(description):
    """Keep the drawing tied to one shot even when the model also appears later."""
    name, separator, models = description.partition("|")
    name = name.strip()
    codes = tuple(item.strip() for item in models.split(",")) if separator else ()
    if (not name or name.casefold() == "pixel" or len(set(codes)) != len(codes)
            or not all(re.fullmatch(r"[A-Za-z0-9_-]+", code) for code in codes)):
        raise ValueError(f"Plano de Blender inválido «{description}». Usá un nombre propio y los códigos de sus modelos.")
    return name, codes


def _shots(descriptions):
    result = {}
    seen = set()
    for description in descriptions:
        name, codes = _shot(description)
        if name.casefold() in seen:
            raise ValueError(f"Se repite el plano de Blender «{name}». Cambiá la puesta y registrá otro plano.")
        seen.add(name.casefold())
        result[name] = codes
    return result


def _demonstrations(fields, used):
    """Keep the shot's intended visible action separate from the viewer's independent account."""
    actions = {}
    for key, description in fields:
        if key != DEMONSTRATION_FIELD:
            continue
        name, separator, action = description.partition("|")
        name = name.strip()
        if not separator or name not in used or name in actions or not explained(action):
            raise ValueError(f"Revisá la demostración «{description}». Indicá una vez el plano y la acción visible.")
        actions[name] = action.strip()
    return actions


def asset_root(video):
    """Locate the workspace of the export, including isolated previews and director attempts."""
    return next((folder.parent for folder in Path(video).absolute().parents if folder.name == EDITED_FOLDER),
                Path(__file__).resolve().parents[1]) / "assets"


def _catalog_path(video, profile):
    if not re.fullmatch(r"[\w-]+", profile):
        raise ValueError("Indicá el perfil de destino antes de usar modelos de la biblioteca de Blender.")
    assets = asset_root(video)
    root = folder_for(assets / profile, "perfil", "recursos")
    if root.resolve() != assets.parent.resolve() / "assets" / profile / "recursos":
        raise ValueError(f"La biblioteca de Blender de {profile} debe estar dentro de la carpeta del perfil.")
    return root / CATALOG_FILE


def _check_file(root, record, field, digest_field, code):
    location = record.get(field)
    if not isinstance(location, str) or not location or Path(location).is_absolute():
        raise ValueError(f"Falta la ruta relativa de {field} en el modelo {code}.")
    path = (root / location).resolve()
    valid = (".blend",) if field == "model" else (".webp", ".png", ".jpg", ".jpeg")
    if not path.is_relative_to(root.resolve()) or path.suffix.lower() not in valid or not path.is_file():
        raise ValueError(f"Revisá {field} del modelo {code} en la biblioteca de Blender del perfil.")
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if not path.stat().st_size or digest.hexdigest() != record.get(digest_field):
        raise ValueError(f"Cambió {field} de {code}. Mostrá la nueva vista y pedí otra aprobación.")


def approved_categories(video, profile, codes):
    """Check exactly the requested models. Unselected alternatives remain private proposals."""
    if not codes:
        return {}
    path = _catalog_path(video, profile)
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Falta la biblioteca de Blender de {profile} en assets/{profile}/recursos/{CATALOG_FILE}.")
    catalog = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(catalog, dict) or catalog.get("profile") != profile
            or not isinstance(catalog.get("assets"), dict)):
        raise ValueError(f"Revisá la identidad y los modelos del catálogo de Blender de {profile}.")
    categories = {}
    for code in sorted(set(codes)):
        record = catalog["assets"].get(code)
        if (not isinstance(record, dict) or record.get("status") != "aprobado"
                or not isinstance(record.get("approval"), str) or not record["approval"].strip()):
            raise ValueError(f"El modelo {code} no tiene aprobación de {profile}. Mostrá la vista y esperá su elección.")
        if not isinstance(record.get("category"), str) or not record["category"].strip():
            raise ValueError(f"Falta la categoría del modelo {code} de {profile}.")
        _check_file(path.parent, record, "model", "sha256", code)
        _check_file(path.parent, record, "preview", "preview_sha256", code)
        categories[code] = record["category"]
    return categories


@dataclass(frozen=True)
class ShotList:
    """The codes and types actually used in each shot, independent of filenames and legacy labels."""
    models: dict
    categories: dict
    demonstrations: dict

    def has_robot(self, description):
        name, _ = _shot(description)
        return any(self.categories[code] == ROBOT_CATEGORY for code in self.models[name])

    def check_label(self, name, label):
        """A matching timestamp alone cannot establish which brand or character was approved."""
        normalized = label.strip().casefold()
        expected = ROBOT_CATEGORY if normalized.startswith("robotito ") else NAMED_MODELS.get(normalized)
        if expected and not any(self.categories[code] == expected for code in self.models.get(name, ())):
            raise ValueError(f"Falta el modelo de {expected} en el plano de Blender «{name or label}».")


def check_shots(video, fields, descriptions, *, approval_required):
    """Cross-check version declarations, the effective plan or layout, and the client's selected models."""
    declared = _shots(value for key, value in fields if key == SHOT_FIELD)
    used = _shots(descriptions)
    missing = declared.keys() - used.keys()
    if missing:
        raise ValueError(f"Faltan planos de Blender pedidos ({', '.join(sorted(missing))}).")
    for name, codes in used.items():
        if name not in declared or declared[name] != codes:
            raise ValueError(f"El plano de Blender «{name}» y sus modelos deben coincidir con project.txt.")
        if approval_required and not codes:
            raise ValueError(f"Al plano de Blender «{name}» le faltan los códigos aprobados del catálogo.")
    profile = dict(fields).get("para", "").casefold()
    categories = approved_categories(video, profile, {code for codes in used.values() for code in codes})
    return ShotList(used, categories, _demonstrations(fields, used))
