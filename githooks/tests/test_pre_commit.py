"""Pruebas del hook de pre-commit (githooks/pre-commit): git no deja commitear con el registro viejo.

Correr con el Python del kit:  python githooks/tests/test_pre_commit.py
Cada prueba arma un repo de git temporal con una copia del repo (sin lo que ignora .gitignore) y commitea de verdad.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

HOOKS_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_FOLDER = os.path.dirname(HOOKS_FOLDER)
GIT_IDENTITY = ("-c", "user.name=Prueba de slate", "-c", "user.email=slate@example.invalid")

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def _git(folder, *arguments):
    return subprocess.run(["git", *GIT_IDENTITY, *arguments], cwd=folder, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def _repo_files():
    """Los archivos del repo tal como están (versionados y nuevos, sin lo que ignora .gitignore)."""
    listing = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=REPO_FOLDER,
                             capture_output=True, check=True)
    return [name for name in listing.stdout.decode("utf-8").split("\0")
            if name and os.path.isfile(os.path.join(REPO_FOLDER, name))]


def _temporary_repo(root):
    """Una copia del repo con el hook activado (core.hooksPath githooks) y un primer commit hecho."""
    repo = os.path.join(root, "slate")
    for name in _repo_files():
        target = os.path.join(repo, name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(os.path.join(REPO_FOLDER, name), target)
    assert _git(repo, "init", "-q").returncode == 0
    assert _git(repo, "config", "core.hooksPath", "githooks").returncode == 0
    _git(repo, "add", ".")
    first = _git(repo, "commit", "-q", "-m", "primer commit")
    assert first.returncode == 0, f"el primer commit tendría que pasar el hook:\n{first.stdout}{first.stderr}"
    return repo


def _commit_a_change(repo, message):
    with open(os.path.join(repo, "nota.txt"), "a", encoding="utf-8") as note:
        note.write(message + "\n")
    _git(repo, "add", "nota.txt")
    return _git(repo, "commit", "-q", "-m", message)


def test_a_commit_with_the_registry_up_to_date_goes_through():
    with tempfile.TemporaryDirectory() as root:
        repo = _temporary_repo(root)
        result = _commit_a_change(repo, "un cambio cualquiera")
        log = _git(repo, "log", "--oneline").stdout
    assert result.returncode == 0, result.stderr
    assert "un cambio cualquiera" in log


def test_a_stale_markdown_blocks_the_commit_and_says_how_to_fix_it():
    with tempfile.TemporaryDirectory() as root:
        repo = _temporary_repo(root)
        _append_to_markdown(repo, "\nuna línea escrita a mano\n")
        _git(repo, "add", "audit/IMPROVEMENTS.md")
        result = _commit_a_change(repo, "con el Markdown viejo")
        log = _git(repo, "log", "--oneline").stdout
    assert result.returncode != 0, "el hook tendría que frenar el commit"
    assert "no está al día" in result.stderr and "python audit/improvements.py" in result.stderr, result.stderr
    assert "con el Markdown viejo" not in log


def _append_to_markdown(repo, text):
    with open(os.path.join(repo, "audit", "IMPROVEMENTS.md"), "a", encoding="utf-8") as markdown:
        markdown.write(text)


def test_a_stale_markdown_in_the_index_blocks_the_commit_even_if_the_disk_copy_is_fine():
    # Lo que se commitea es el index: un Markdown viejo agregado con git add no pasa aunque en el disco esté bien.
    with tempfile.TemporaryDirectory() as root:
        repo = _temporary_repo(root)
        _append_to_markdown(repo, "\nuna línea escrita a mano\n")
        _git(repo, "add", "audit/IMPROVEMENTS.md")
        restored = _git(repo, "restore", "--source=HEAD", "--worktree", "--", "audit/IMPROVEMENTS.md")
        assert restored.returncode == 0, restored.stderr                                 # el disco vuelve a estar bien
        result = _git(repo, "commit", "-q", "-m", "con el Markdown viejo en el index")
        log = _git(repo, "log", "--oneline").stdout
    assert result.returncode != 0 and "no está al día" in result.stderr, result.stderr
    assert "con el Markdown viejo en el index" not in log


def test_only_what_is_committed_counts_a_stale_disk_copy_left_out_does_not_block():
    with tempfile.TemporaryDirectory() as root:
        repo = _temporary_repo(root)
        _append_to_markdown(repo, "\ncambio sin agregar\n")       # queda fuera del commit
        result = _commit_a_change(repo, "solo la nota")
        log = _git(repo, "log", "--oneline").stdout
    assert result.returncode == 0, result.stderr
    assert "solo la nota" in log


def test_git_commit_all_checks_the_files_it_adds():
    # «git commit -a» arma su propio index (GIT_INDEX_FILE): el hook tiene que revisar ese.
    with tempfile.TemporaryDirectory() as root:
        repo = _temporary_repo(root)
        _append_to_markdown(repo, "\nuna línea escrita a mano\n")
        result = _git(repo, "commit", "-q", "-a", "-m", "todo junto")
    assert result.returncode != 0 and "no está al día" in result.stderr, result.stderr


def test_an_invalid_registry_blocks_the_commit():
    with tempfile.TemporaryDirectory() as root:
        repo = _temporary_repo(root)
        registry = os.path.join(repo, "audit", "improvements.json")
        with open(registry, encoding="utf-8") as source:
            text = source.read()
        with open(registry, "w", encoding="utf-8", newline="\n") as target:
            target.write(text.replace('"impact": "high"', '"impact": "altísimo"', 1))
        _git(repo, "add", "audit/improvements.json")
        result = _commit_a_change(repo, "con el registro roto")
    assert result.returncode != 0 and "problema" in result.stderr, result.stderr


def test_a_broken_script_example_in_the_index_blocks_the_commit():
    """Validate both the evidence and the reasons to watch in the staged example."""
    with tempfile.TemporaryDirectory() as root:
        repo = _temporary_repo(root)
        relative_path = "skill-rules/estudios/hook-example.review.json"
        filename = os.path.join(repo, relative_path)
        with open(filename, encoding="utf-8") as source:
            review = json.load(source)
        review["openings"][1]["answer"] = "unlinked"
        review["openings"][2]["pattern"]["motive"] = review["openings"][0]["pattern"]["motive"]
        with open(filename, "w", encoding="utf-8") as target:
            json.dump(review, target)
        _git(repo, "add", relative_path)
        restored = _git(repo, "restore", "--source=HEAD", "--worktree", "--", relative_path)
        assert restored.returncode == 0, restored.stderr
        result = _git(repo, "commit", "-q", "-m", "sin prueba en G2 y con el mismo motivo en G1 y G3")
    assert result.returncode != 0 and "G2 proof.missing" in result.stderr, result.stderr
    assert "G1/G3 variety.motive" in result.stderr, result.stderr


def run_all():
    if shutil.which("git") is None:
        print("  · git no está instalado: no hay hook que probar")
        return 0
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
