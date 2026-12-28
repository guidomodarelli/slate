"""Use the same template in a new workspace and in an existing project."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from folder_layout import folder_for  # noqa: E402


def test_new_project_creates_only_the_purpose_requested(tmp_path):
    root = tmp_path / "assets" / "persona"
    assert folder_for(root, "perfil", "fondos") == root / "fondos"
    assert folder_for(root, "perfil", "proyectos") == root / "proyectos"
    assert not root.exists()
    scene = folder_for(root, "perfil", "escenas", create=True)
    assert scene == root / "recursos" / "escenas" and scene.is_dir()
    assert not (root / "fondos").exists()
    (scene / "plano.blend").write_bytes(b"antes")
    assert (folder_for(root, "perfil", "escenas", create=True) / "plano.blend").read_bytes() == b"antes"
    assert folder_for(root, "perfil", "generadores") == root / "recursos" / "estudio"
    assert folder_for(tmp_path, "proyecto", "planes") == tmp_path / "planes"
    assert folder_for(tmp_path, "trabajo", "escenas") == tmp_path / "escenas"
    assert folder_for(tmp_path, "revision", "cuadros") == tmp_path / "cuadros"


@pytest.mark.parametrize("scope,role", [("perfil", "interiores"), ("perfil", "../otro"),
                                         ("proyecto", "fuentes"), ("desconocido", "escenas")])
def test_unknown_purposes_are_not_created(tmp_path, scope, role):
    with pytest.raises(ValueError, match="edicion.json"):
        folder_for(tmp_path, scope, role, create=True)
    assert not list(tmp_path.iterdir())


def test_linked_folders_cannot_create_resources_for_another_profile(tmp_path):
    other = tmp_path / "otro"
    other.mkdir()
    root = tmp_path / "perfil"
    root.mkdir()
    (root / "recursos").symlink_to(other, target_is_directory=True)
    with pytest.raises(ValueError, match="enlaces"):
        folder_for(root, "perfil", "modelos", create=True)
    assert not list(other.iterdir())
