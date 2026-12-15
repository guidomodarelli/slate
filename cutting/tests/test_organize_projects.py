"""Pruebas del orden de los proyectos (cutting/organize_projects.py y cutting/project_migration.py).

Correr con el Python del kit (no necesita pytest):  python cutting/tests/test_organize_projects.py

Arman un «3 Editados» de verdad en una carpeta temporal (archivos reales con sus JSON y sus rutas relativas y absolutas),
corren la herramienta real y miran lo que quedó en el disco: dónde está cada archivo, que las rutas de los JSON sigan
llegando a lo que apuntaban y que nada se pise ni se pierda. No hay mocks y nada toca «2 Crudos» ni el «3 Editados» real.
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import traceback

CUTTING_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, CUTTING_FOLDER)

import cutting_paths  # noqa: E402,F401
import organize_projects  # noqa: E402
from checks import load_cuts_manifest  # noqa: E402
from project_migration import apply_plan, plan_project, plan_projects  # noqa: E402
from reel_contracts import find_cuts_manifest, find_project_file, next_version_number  # noqa: E402

CRUDE_NAME = "clip.MOV"


def write(path, content=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(content, bytes) else "w"
    with open(path, mode, **({} if isinstance(content, bytes) else {"encoding": "utf-8"})) as handle:
        handle.write(content)


def write_json(path, document, indent=1):
    write(path, json.dumps(document, ensure_ascii=False, indent=indent) + "\n")


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def snapshot(root):
    """{ruta relativa: sha1} de todos los archivos: para comparar antes y después."""
    result = {}
    for folder, _, names in os.walk(root):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, "rb") as handle:
                result[os.path.relpath(path, root)] = hashlib.sha1(handle.read()).hexdigest()
    return result


def cuts_document(raw_relative, words_relative, extra=None):
    return {"fuente": raw_relative, "transcripcion_fuente": words_relative, "segmentos": [[0.5, 3.0]], **(extra or {})}


def make_workspace(root):
    """Una carpeta de trabajo con un crudo, un proyecto de dos versiones sueltas, otro de varias piezas y basura."""
    crude = os.path.join(root, "2 Crudos", CRUDE_NAME)
    write(crude)
    edited = os.path.join(root, "3 Editados")
    project = os.path.join(edited, "clip")
    write(os.path.join(project, "project.txt"), "para: ana\nestilo: kinetic\n")
    write(os.path.join(project, "plan.py"), "print('plan')\n")
    write(os.path.join(project, "notes.txt"), "algo que no se clasifica")
    write(os.path.join(project, "assets", "logo.png"))
    # la transcripción y el corte del crudo
    write_json(os.path.join(project, "clip.words.json"), [{"word": "hola", "start": 0.6, "end": 0.9}])
    write(os.path.join(project, "clip.txt"), "hola")
    write(os.path.join(project, "clip.pause_marks.json"), json.dumps({"schema": "slate.pause_marks/1", "source": "../../2 Crudos/clip.MOV", "marks": []}))
    write(os.path.join(project, "clip_cut.mp4"), b"corte")
    write_json(os.path.join(project, "clip_cut.cuts.json"), cuts_document("../../2 Crudos/clip.MOV", "clip.words.json"))
    write_json(os.path.join(project, "clip_cut.words.json"), [{"word": "hola", "start": 0.1, "end": 0.4}])
    write_json(os.path.join(project, "clip_cut.pauses.json"), {"schema": "slate.cut_pauses/1", "source": "../../2 Crudos/clip.MOV",
                                                              "transcript": "clip.words.json", "motion_source": "../../2 Crudos/clip.MOV",
                                                              "pauses": []})
    write(os.path.join(project, "clip_cut.eyes.json"), "{}")
    write(os.path.join(project, "clip_cut.eyes.json.span"), "105.3")
    # dos versiones sueltas, con sus acompañantes, su .work y su review
    for number in (1, 2):
        stem = f"reel_v{number}"
        write(os.path.join(project, f"{stem}.mp4"), f"video {number}".encode())
        write_json(os.path.join(project, f"{stem}.cuts.json"), cuts_document("../../2 Crudos/clip.MOV", "clip.words.json"))
        write_json(os.path.join(project, f"{stem}.words.json"), [])
        write_json(os.path.join(project, f"{stem}.layout.json"), {"schema": "slate.reel_layout/2"})
        write_json(os.path.join(project, f"{stem}.sound.json"), {"music": [{"file": "score.wav"}]})
        write(os.path.join(project, "review", f"{stem}_frames.jpg"))
        write(os.path.join(project, "review", f"{stem}_frames_2.jpg"))
        write(os.path.join(project, "review", f"{stem}_phone.jpg"))
        work = os.path.join(project, f"{stem}.work")
        write(os.path.join(work, "score.wav"))
        write_json(os.path.join(work, "job.json"), {"output": os.path.join(project, f"{stem}.mp4"),
                                                    "input": os.path.join(work, "clip-1", "image.mp4")})
        write(os.path.join(work, "clip-1", "image.mp4"))
    write_json(os.path.join(project, "reel_v2.director.json"), {
        "output": os.path.join(project, "reel_v2.mp4"),
        "attempts": [{"checks": [{"message": f"96 cuadros: {os.path.join(project, 'review', 'reel_v2_frames.jpg')}, y más"}]}]})
    # varias piezas: un gancho con su project.txt propio, y piezas con su archivo
    hook = os.path.join(project, "gancho-1")
    write(os.path.join(hook, "project.txt"), "para: ana\n")
    write(os.path.join(hook, "reel_v3.mp4"))
    write_json(os.path.join(hook, "reel_v3.cuts.json"), {"piezas": [
        {"fuente": "../../../2 Crudos/clip.MOV", "transcripcion_fuente": "../clip.words.json", "segmentos": [[1, 2]], "duracion": 1}],
        "piezas_unidas": [{"video": "../pieces/hook1_v1.mp4", "lista": "../pieces/hook1_v1.cuts.json"}]})
    write(os.path.join(hook, "review", "reel_v3_frames.jpg"))
    pieces = os.path.join(project, "pieces")
    write(os.path.join(pieces, "hook1_v1.mp4"))
    write_json(os.path.join(pieces, "hook1_v1.cuts.json"), cuts_document("../../../2 Crudos/clip.MOV", "../clip.words.json"))
    write(os.path.join(pieces, "hook1_v1.layout.json"), "{}")
    write(os.path.join(pieces, "body_v1.mp4"))
    write(os.path.join(pieces, "body_v1.sound.json"), "{}")
    write(os.path.join(pieces, "hook1_v10b.mp4"))
    write(os.path.join(pieces, "hook1_v10b.layout.json"), "{}")
    write(os.path.join(pieces, "old", "hook1_v1.mp4"), b"viejo")
    write(os.path.join(pieces, "old", "hook1_v1.layout.json"), "{}")
    write(os.path.join(pieces, "frames_hook1", "cuadro_1.png"))
    # pruebas del verificador que sobraron
    write(os.path.join(project, "check-AbC123", "project.txt"), "para: x\n")
    write(os.path.join(project, "check-AbC123", "reel_v6.mp4"))
    # otro proyecto: una edición sin versión numerada, en su propia carpeta
    write(os.path.join(edited, "suelto", "demo.mp4"))
    write(os.path.join(edited, "suelto", "demo.layout.json"), "{}")
    write(os.path.join(edited, "suelto", "review", "demo_frames.jpg"))
    return edited, project


class Workspace:
    def __enter__(self):
        self.root = tempfile.mkdtemp(prefix="organize-test-")
        self.edited, self.project = make_workspace(self.root)
        return self

    def __exit__(self, *exception):
        shutil.rmtree(self.root, ignore_errors=True)

    def path(self, *parts):
        return os.path.join(self.project, *parts)

    def organize(self, *flags):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = organize_projects.main([self.edited, "--json", *flags])
        return code, json.loads(output.getvalue())


def test_the_plan_changes_nothing():
    with Workspace() as workspace:
        before = snapshot(workspace.root)
        code, document = workspace.organize()
        assert code == 0 and document["aplicado"] is False
        assert snapshot(workspace.root) == before, "el plan sin --apply tocó el disco"
        clip = next(project for project in document["proyectos"] if project["proyecto"] == "clip")
        assert clip["movimientos"] > 0 and "cortes" in clip["destinos"] and "v1" in clip["destinos"]


def test_each_version_ends_in_its_folder_with_everything_that_goes_with_it():
    with Workspace() as workspace:
        code, _ = workspace.organize("--apply")
        assert code == 0
        for number in (1, 2):
            folder = workspace.path(f"v{number}")
            expected = {f"reel_v{number}.mp4", f"reel_v{number}.cuts.json", f"reel_v{number}.words.json",
                        f"reel_v{number}.layout.json", f"reel_v{number}.sound.json", f"reel_v{number}.work", "review"}
            assert expected <= set(os.listdir(folder)), os.listdir(folder)
            assert sorted(os.listdir(os.path.join(folder, "review"))) == [
                f"reel_v{number}_frames.jpg", f"reel_v{number}_frames_2.jpg", f"reel_v{number}_phone.jpg"]
            assert os.path.isfile(os.path.join(folder, f"reel_v{number}.work", "score.wav"))
        assert not os.path.exists(workspace.path("review")), "la carpeta review/ vacía tendría que irse"
        assert not os.path.exists(workspace.path("reel_v1.mp4"))
        assert os.path.isfile(workspace.path("gancho-1", "v3", "reel_v3.mp4"))
        assert os.path.isfile(workspace.path("gancho-1", "v3", "review", "reel_v3_frames.jpg"))
        assert os.path.isfile(os.path.join(workspace.edited, "suelto", "demo", "demo.mp4"))
        assert os.path.isfile(os.path.join(workspace.edited, "suelto", "demo", "review", "demo_frames.jpg"))


def test_cuts_transcripts_and_pieces_go_where_the_layout_says():
    with Workspace() as workspace:
        workspace.organize("--apply")
        cuts = set(os.listdir(workspace.path("cortes")))
        assert {"clip.words.json", "clip.txt", "clip.pause_marks.json", "clip_cut.mp4", "clip_cut.cuts.json",
                "clip_cut.words.json", "clip_cut.pauses.json", "clip_cut.eyes.json", "clip_cut.eyes.json.span"} == cuts
        assert sorted(os.listdir(workspace.path("pieces", "v1"))) == [
            "body_v1.mp4", "body_v1.sound.json", "hook1_v1.cuts.json", "hook1_v1.layout.json", "hook1_v1.mp4", "old"]
        assert sorted(os.listdir(workspace.path("pieces", "v1", "old"))) == ["hook1_v1.layout.json", "hook1_v1.mp4"]
        assert sorted(os.listdir(workspace.path("pieces", "v10b"))) == ["hook1_v10b.layout.json", "hook1_v10b.mp4"]
        with open(workspace.path("pieces", "v1", "old", "hook1_v1.mp4"), "rb") as handle:
            assert handle.read() == b"viejo", "el archivo de old/ no se pisó con el de pieces/"


def test_the_paths_inside_the_json_still_reach_what_they_pointed_at():
    with Workspace() as workspace:
        workspace.organize("--apply")
        crude = os.path.join(workspace.root, "2 Crudos", CRUDE_NAME)
        for manifest_path in (workspace.path("v1", "reel_v1.cuts.json"), workspace.path("cortes", "clip_cut.cuts.json")):
            manifest = load_cuts_manifest(manifest_path)
            folder = os.path.dirname(manifest_path)
            assert os.path.samefile(os.path.join(folder, manifest["fuente"]), crude)
            assert os.path.samefile(os.path.join(folder, manifest["transcripcion_fuente"]), workspace.path("cortes", "clip.words.json"))
        multi = load_cuts_manifest(workspace.path("gancho-1", "v3", "reel_v3.cuts.json"))
        folder = workspace.path("gancho-1", "v3")
        piece = multi["piezas"][0]
        assert os.path.samefile(os.path.join(folder, piece["fuente"]), crude)
        assert os.path.samefile(os.path.join(folder, piece["transcripcion_fuente"]), workspace.path("cortes", "clip.words.json"))
        joined = multi["piezas_unidas"][0]
        assert os.path.samefile(os.path.join(folder, joined["video"]), workspace.path("pieces", "v1", "hook1_v1.mp4"))
        assert os.path.samefile(os.path.join(folder, joined["lista"]), workspace.path("pieces", "v1", "hook1_v1.cuts.json"))
        pauses = read_json(workspace.path("cortes", "clip_cut.pauses.json"))
        folder = workspace.path("cortes")
        assert os.path.samefile(os.path.join(folder, pauses["source"]), crude)
        assert pauses["transcript"] == "clip.words.json"
        marks = read_json(workspace.path("cortes", "clip.pause_marks.json"))
        assert os.path.samefile(os.path.join(folder, marks["source"]), crude)
        assert find_cuts_manifest(workspace.path("v2", "reel_v2.mp4")) == workspace.path("v2", "reel_v2.cuts.json")


def test_absolute_paths_in_reports_and_work_files_follow_the_move_even_inside_a_message():
    with Workspace() as workspace:
        workspace.organize("--apply")
        report = read_json(workspace.path("v2", "reel_v2.director.json"))
        assert report["output"] == workspace.path("v2", "reel_v2.mp4")
        assert workspace.path("v2", "review", "reel_v2_frames.jpg") in report["attempts"][0]["checks"][0]["message"]
        job = read_json(workspace.path("v1", "reel_v1.work", "job.json"))
        assert job["output"] == workspace.path("v1", "reel_v1.mp4")
        assert job["input"] == workspace.path("v1", "reel_v1.work", "clip-1", "image.mp4") and os.path.isfile(job["input"])
        assert read_json(workspace.path("v1", "reel_v1.sound.json")) == {"music": [{"file": "score.wav"}]}, \
            "un nombre de archivo sin carpeta no tiene que cambiar"


def test_the_json_keeps_its_indentation_so_the_diff_is_only_the_paths():
    with Workspace() as workspace:
        workspace.organize("--apply")
        with open(workspace.path("v1", "reel_v1.cuts.json"), encoding="utf-8") as handle:
            text = handle.read()
        assert text.startswith('{\n "fuente"') and text.endswith("}\n")


def test_running_it_again_changes_nothing():
    with Workspace() as workspace:
        workspace.organize("--apply", "--delete-check-folders")
        before = snapshot(workspace.root)
        code, document = workspace.organize()
        assert code == 0
        assert all(project["movimientos"] == 0 and project["rutas_reescritas"] == 0 for project in document["proyectos"])
        workspace.organize("--apply")
        assert snapshot(workspace.root) == before


def test_nothing_is_overwritten_and_a_conflicting_group_stays_whole():
    with Workspace() as workspace:
        taken = workspace.path("v1", "reel_v1.mp4")
        write(taken, b"ya estaba")
        code, document = workspace.organize("--apply")
        assert code == 1 and document["ok"] is False
        clip = next(project for project in document["proyectos"] if project["proyecto"] == "clip")
        assert any("reel_v1" in conflict["grupo"] for conflict in clip["conflictos"])
        with open(taken, "rb") as handle:
            assert handle.read() == b"ya estaba"
        assert os.path.isfile(workspace.path("reel_v1.mp4")) and os.path.isfile(workspace.path("reel_v1.cuts.json")), \
            "un grupo con conflicto se queda entero donde estaba"
        assert os.path.isfile(workspace.path("v2", "reel_v2.mp4")), "lo que no choca sí se ordena"


def test_what_it_cannot_classify_stays_in_place_and_is_listed():
    with Workspace() as workspace:
        code, document = workspace.organize("--apply")
        clip = next(project for project in document["proyectos"] if project["proyecto"] == "clip")
        assert "notes.txt" in clip["sin_clasificar"] and os.path.join("assets", "logo.png") in clip["sin_clasificar"]
        assert os.path.join("pieces", "frames_hook1", "cuadro_1.png") in clip["sin_clasificar"]
        assert os.path.isfile(workspace.path("notes.txt")) and os.path.isfile(workspace.path("assets", "logo.png"))
        assert os.path.isfile(workspace.path("plan.py")) and os.path.isfile(workspace.path("project.txt"))
        assert os.path.isfile(workspace.path("gancho-1", "project.txt"))


def test_check_folders_are_never_migrated_and_are_deleted_only_when_asked():
    with Workspace() as workspace:
        _, document = workspace.organize()
        clip = next(project for project in document["proyectos"] if project["proyecto"] == "clip")
        assert clip["pruebas_check"] == ["check-AbC123"]
        workspace.organize("--apply")
        assert os.path.isfile(workspace.path("check-AbC123", "reel_v6.mp4")), "sin la opción no se borra ni se mueve"
        assert not os.path.exists(workspace.path("v6"))
        workspace.organize("--apply", "--delete-check-folders")
        assert not os.path.exists(workspace.path("check-AbC123"))


def test_crude_files_are_never_touched():
    with Workspace() as workspace:
        crudes = os.path.join(workspace.root, "2 Crudos")
        before = snapshot(crudes)
        workspace.organize("--apply", "--delete-check-folders")
        assert snapshot(crudes) == before


def test_no_file_is_lost_and_the_only_changed_contents_are_the_json_with_paths():
    with Workspace() as workspace:
        before = {os.path.basename(path): digest for path, digest in snapshot(workspace.project).items()
                  if "check-" not in path and "old" not in path.split(os.sep)}
        workspace.organize("--apply")
        after = {os.path.basename(path): digest for path, digest in snapshot(workspace.project).items() if "old" not in path.split(os.sep)}
        for name, digest in before.items():
            if name.endswith(".json") and name.split(".")[0] in ("reel_v1", "reel_v2", "reel_v3", "job", "clip_cut", "clip", "hook1_v1"):
                continue   # tienen rutas: su contenido puede cambiar
            assert after.get(name) == digest, f"{name} se perdió o cambió"


def test_the_numbering_of_the_next_version_continues_after_migrating():
    with Workspace() as workspace:
        assert next_version_number(workspace.project) == 3, "versiones sueltas v1 y v2"
        workspace.organize("--apply")
        assert next_version_number(workspace.project) == 3, "cortes/ y pieces/ no son versiones: siguen v1 y v2"
        assert next_version_number(workspace.path("gancho-1")) == 4
        assert next_version_number(workspace.path("pieces")) == 11, "v10b cuenta como 10"


def test_the_project_file_is_found_from_a_version_folder_after_migrating():
    with Workspace() as workspace:
        workspace.organize("--apply")
        assert find_project_file(workspace.path("v1")) == workspace.path("project.txt")
        assert find_project_file(workspace.path("gancho-1", "v3")) == workspace.path("gancho-1", "project.txt")
        assert find_project_file(workspace.path("cortes")) == workspace.path("project.txt")


def test_one_project_folder_can_be_planned_alone():
    with Workspace() as workspace:
        plan = plan_project(workspace.project)
        assert plan.name == "clip" and plan.moves and not plan.conflicts
        assert [project.name for project in plan_projects(workspace.edited)] == ["clip", "suelto"]
        apply_plan(plan)
        assert os.path.isfile(workspace.path("v1", "reel_v1.mp4"))
        assert os.path.isfile(os.path.join(workspace.edited, "suelto", "demo.mp4")), "el otro proyecto no se tocó"


def test_the_command_line_needs_apply_to_delete_and_reports_a_missing_folder():
    with Workspace() as workspace:
        assert workspace.organize("--delete-check-folders")[0] == 2
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
            code = organize_projects.main([os.path.join(workspace.root, "no-existe")])
        assert code == 2 and "no existe" in errors.getvalue()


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
