"""Resolve typography for one project without changing the machine's default fonts."""
from functools import wraps
from pathlib import Path

import kinetic_paths
from fonts import current_brand_fonts, load_brand_fonts, use_brand_fonts
from reel_contracts import EDITED_FOLDER, PROFILE_PATTERN, find_project_file, profile_folder, version_destination
from folder_layout import folder_for


def project_fonts(output, source):
    """Prefer the version, then the project, then its named profile."""
    version = version_destination(output).parent
    root = next((folder.parent for folder in version.parents if folder.name == EDITED_FOLDER), None)
    def shared_fonts():
        if root:
            common = folder_for(root / "assets" / "common", "perfil", "recursos")
            if common.resolve() != common:
                raise ValueError("Revisá el enlace a la biblioteca tipográfica común.")
            return load_brand_fonts(common) or current_brand_fonts()
        return current_brand_fonts()

    selected = load_brand_fonts(version)
    if selected:
        return selected
    project = find_project_file(version) or find_project_file(Path(source).parent)
    if not project:
        return shared_fonts()
    project = Path(project)
    selected = load_brand_fonts(project.parent)
    if selected:
        return selected
    for line in project.read_text(encoding="utf-8-sig").splitlines():
        key, _, name = line.partition(":")
        name = name.strip()
        if key.strip().casefold() == "para" and PROFILE_PATTERN.fullmatch(name):
            workspace = next((folder.parent for folder in project.absolute().parents
                              if folder.name == EDITED_FOLDER), Path(kinetic_paths.REPO_FOLDER))
            assets = workspace / "assets"
            resources = folder_for(profile_folder(assets, name), "perfil", "recursos")
            if assets.is_symlink():
                raise ValueError("Revisá el enlace a los recursos tipográficos del proyecto.")
            return (load_brand_fonts(profile_folder(workspace / "profiles", name))
                    or load_brand_fonts(resources) or shared_fonts())
    return shared_fonts()


def with_plan_fonts(function):
    """Render stills and exports in the same font context in which text was measured."""
    @wraps(function)
    def scoped(plan, *args, **kwargs):
        with use_brand_fonts(plan.brand_fonts):
            return function(plan, *args, **kwargs)
    return scoped
