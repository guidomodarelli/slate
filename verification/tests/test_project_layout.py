"""Tests for the one-folder-per-version layout of a project (verification/reel_contracts.py: next_version_number,
find_project_file, is_version_folder_name) and for the readers that depend on it (kinetic_delivery.project_requirements).

Run with the kit Python (no pytest needed):  python verification/tests/test_project_layout.py
They use real files in a temporary folder; nothing is written to «2 Crudos» or «3 Editados».
"""
import os
import shutil
import sys
import tempfile
import traceback

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from kinetic_delivery import project_requirements  # noqa: E402
from reel_contracts import (EDITED_FOLDER, find_project_file, is_version_folder_name,  # noqa: E402
                            next_version_number)


def touch(path, content=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)


class Folder:
    def __enter__(self):
        self.root = tempfile.mkdtemp(prefix="layout-test-")
        return self

    def __exit__(self, *exception):
        shutil.rmtree(self.root, ignore_errors=True)

    def path(self, *parts):
        return os.path.join(self.root, *parts)


def test_a_folder_with_no_versions_starts_at_one_even_if_it_does_not_exist():
    with Folder() as folder:
        assert next_version_number(folder.path("nuevo")) == 1
        os.makedirs(folder.path("vacio"))
        assert next_version_number(folder.path("vacio")) == 1


def test_loose_files_of_the_old_layout_count():
    with Folder() as folder:
        for name in ("reel_v1.mp4", "reel_v2.cuts.json", "reel_v12.work"):
            touch(folder.path("proy", name)) if not name.endswith(".work") else os.makedirs(folder.path("proy", name))
        assert next_version_number(folder.path("proy")) == 13


def test_version_folders_count_and_a_letter_variant_is_its_number():
    with Folder() as folder:
        for name in ("v1", "v9", "v10b"):
            os.makedirs(folder.path("proy", name))
        assert next_version_number(folder.path("proy")) == 11


def test_numbering_continues_across_both_layouts_at_once():
    with Folder() as folder:
        touch(folder.path("proy", "reel_v7.mp4"))
        os.makedirs(folder.path("proy", "v12"))
        os.makedirs(folder.path("proy", "v3"))
        assert next_version_number(folder.path("proy")) == 13


def test_what_is_not_a_version_does_not_count():
    with Folder() as folder:
        for name in ("cortes", "pieces", "review", "valores", "v", "version2"):
            os.makedirs(folder.path("proy", name))
        touch(folder.path("proy", "vx"))
        touch(folder.path("proy", "v50"))            # a file named like a version folder is not a folder
        touch(folder.path("proy", "reel_vfinal.mp4"))
        touch(folder.path("proy", "hook1_v40.mp4"))   # only reel_v<N> files are versions of the project
        assert next_version_number(folder.path("proy")) == 1


def test_version_folder_names():
    assert all(is_version_folder_name(name) for name in ("v1", "v12", "v10b"))
    assert not any(is_version_folder_name(name) for name in ("cortes", "v", "vx", "v1.mp4", "reel_v1", "pieces"))


def test_the_project_file_is_the_one_of_the_version_folder_or_the_ones_above_it():
    with Folder() as folder:
        touch(folder.path(EDITED_FOLDER, "multitas", "gancho-1", "project.txt"), "estilo: kinetic\n")
        touch(folder.path(EDITED_FOLDER, "multitas", "gancho-1", "v12", "reel_v12.mp4"))
        touch(folder.path(EDITED_FOLDER, "otro", "project.txt"), "para: x\n")
        os.makedirs(folder.path(EDITED_FOLDER, "otro", "cortes"))
        os.makedirs(folder.path(EDITED_FOLDER, "otro", "v1"))
        assert find_project_file(folder.path(EDITED_FOLDER, "multitas", "gancho-1", "v12")) == \
            folder.path(EDITED_FOLDER, "multitas", "gancho-1", "project.txt")
        assert find_project_file(folder.path(EDITED_FOLDER, "otro", "v1")) == folder.path(EDITED_FOLDER, "otro", "project.txt")
        assert find_project_file(folder.path(EDITED_FOLDER, "otro", "cortes")) == folder.path(EDITED_FOLDER, "otro", "project.txt")
        assert find_project_file(folder.path(EDITED_FOLDER, "multitas", "pieces", "v1")) is None, \
            "pieces/ no tiene project.txt y «multitas» tampoco: no se sube más"


def test_the_legacy_project_file_name_is_found_too():
    with Folder() as folder:
        touch(folder.path(EDITED_FOLDER, "viejo", "proyecto.txt"), "para: x\n")
        assert find_project_file(folder.path(EDITED_FOLDER, "viejo", "v2")) == folder.path(EDITED_FOLDER, "viejo", "proyecto.txt")


def test_the_search_never_goes_above_the_edited_folder():
    with Folder() as folder:
        touch(folder.path("project.txt"), "estilo: kinetic\n")
        os.makedirs(folder.path(EDITED_FOLDER, "proy", "v1"))
        assert find_project_file(folder.path(EDITED_FOLDER, "proy", "v1")) is None


def test_the_kinetic_requirements_come_from_the_project_above_the_version_folder():
    with Folder() as folder:
        project = folder.path(EDITED_FOLDER, "proy")
        touch(os.path.join(project, "project.txt"), "para: ana\nestilo: kinetic\nrecurso: Candado\n")
        touch(os.path.join(project, "v2", "reel_v2.mp4"))
        assert project_requirements(os.path.join(project, "v2", "reel_v2.mp4")) == (True, ["candado"])
        touch(os.path.join(project, "reel_v1.mp4"))
        assert project_requirements(os.path.join(project, "reel_v1.mp4")) == (True, ["candado"]), "la forma vieja sigue"
        assert project_requirements(folder.path("suelto", "reel_v1.mp4")) == (False, [])


def run_all():
    tests = [(name, function) for name, function in sorted(globals().items()) if name.startswith("test_") and callable(function)]
    failures = 0
    for name, function in tests:
        try:
            function()
            print(f"  ✔ {name}")
        except Exception:
            failures += 1
            print(f"  ✘ {name}\n{traceback.format_exc()}")
    print(f"{len(tests) - failures}/{len(tests)} pruebas pasaron")
    return failures


if __name__ == "__main__":
    sys.exit(1 if run_all() else 0)
