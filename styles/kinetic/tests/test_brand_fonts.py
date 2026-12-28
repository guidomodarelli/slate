"""Verify brand-specific lettering on Pillow, SVG and spawned workers."""
import json
import multiprocessing
from pathlib import Path
import shutil
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fonts
from text_layers import WordSpec, build_karaoke
from typography import GROTESK, HEAVY, load_font, measure
from web_type import font_faces, svg_word


def _manifest(folder, data):
    (folder / "fonts.json").write_text(json.dumps(data), encoding="utf8")
    return fonts.load_brand_fonts(folder)


def _sample():
    block = build_karaoke([WordSpec("Ágil", 0)], (420, 620), 52, .8)[0]
    word = block.words[0]
    faces = {}
    svg_word(word, faces, 1, False)
    return (measure("Ágil", GROTESK, 52), load_font(HEAVY.font_path, 52).getname(),
            word.image.tobytes(), font_faces(faces))


def _registered_fonts():
    return Path(fonts.find_font("grotesk")), Path(fonts.find_font("serif"))


def test_only_current_project_metadata_can_select_the_brand(tmp_path):
    from brand import project_fonts
    regular, serif = _registered_fonts()
    shutil.copyfile(regular, tmp_path / "Display.ttf")
    shutil.copyfile(serif, tmp_path / "Text.ttf")
    expected = _manifest(tmp_path, {"heavy": "Display.ttf", "grotesk": "Text.ttf"})
    video = tmp_path / "v1" / "reel_v1.mp4"
    cut = tmp_path / "cuts" / "take_cut.mp4"
    metadata = tmp_path / "proyecto.txt"
    metadata.write_text("para: demo\n", encoding="utf8")
    assert project_fonts(video, cut) == {}
    metadata.rename(tmp_path / "project.txt")
    assert project_fonts(video, cut) == expected


def test_projects_share_neither_glyphs_nor_cached_sizes(tmp_path, monkeypatch):
    regular, serif = _registered_fonts()
    private = tmp_path / "local"
    private.mkdir()
    shutil.copyfile(serif, private / "Personal.ttf")
    monkeypatch.setenv("KINETIC_FONTS_DIR", str(regular.parent))
    assert fonts.load_brand_fonts(tmp_path) == {}
    first = _manifest(tmp_path, {"heavy": regular.name, "grotesk": "local/Personal.ttf"})
    second = _manifest(tmp_path, {"heavy": "local/Personal.ttf", "grotesk": regular.name, "serif": regular.name})
    with fonts.use_brand_fonts(first):
        original = _sample()
        with fonts.use_brand_fonts(second):
            other = _sample()
            assert all(left != right for left, right in zip(original, other))
            assert Path(fonts.resolve("serif")).samefile(regular)
        assert _sample() == original
        with multiprocessing.get_context("spawn").Pool(
            1, initializer=fonts.set_brand_fonts, initargs=(fonts.current_brand_fonts(),)
        ) as pool:
            assert pool.apply(_sample) == original
    assert fonts.current_brand_fonts() == {}


@pytest.mark.parametrize("value", ["../x.ttf", "C:\\x.ttf", "/x.ttf", "x.exe", None, "", "missing.ttf"])
def test_invalid_brand_path_fails_before_layout(tmp_path, value):
    with pytest.raises(ValueError, match="heavy"):
        _manifest(tmp_path, {"heavy": value, "grotesk": "missing.ttf"})


def test_broken_local_font_never_falls_back_to_system_name(tmp_path):
    regular, _ = _registered_fonts()
    (tmp_path / regular.name).write_bytes(b"invalid")
    with pytest.raises(ValueError, match="heavy"):
        _manifest(tmp_path, {"heavy": regular.name, "grotesk": regular.name})


@pytest.mark.parametrize("manifest", [None, {}, {"heavy": "A.ttf"}, {"heavy": "", "grotesk": "", "other": ""}])
def test_incomplete_or_unknown_roles_are_rejected(tmp_path, manifest):
    with pytest.raises(ValueError, match="fonts.json"):
        _manifest(tmp_path, manifest)


def test_replacing_font_under_same_filename_updates_pillow_and_svg(tmp_path):
    regular, serif = _registered_fonts()
    target = tmp_path / "Marca.ttf"
    shutil.copyfile(regular, target)
    with fonts.use_brand_fonts(_manifest(tmp_path, {"heavy": target.name, "grotesk": target.name})):
        before = _sample()
    shutil.copyfile(serif, target)
    with fonts.use_brand_fonts(fonts.load_brand_fonts(tmp_path)):
        after = _sample()
    assert all(left != right for left, right in zip(before, after))


def test_the_same_project_reads_the_selected_clients_portable_typefaces(tmp_path):
    from brand import project_fonts
    regular, serif = _registered_fonts()
    library = tmp_path / "assets" / "demo" / "recursos"
    library.mkdir(parents=True)
    shutil.copyfile(regular, library / "Display.ttf")
    shutil.copyfile(serif, library / "Text.ttf")
    expected = _manifest(library, {"heavy": "Display.ttf", "grotesk": "Text.ttf"})
    base = tmp_path / "3 Edited" / "proyecto"
    base.mkdir(parents=True)
    project = base / "project.txt"
    project.write_text("para: demo\n", encoding="utf8")
    output, source = base / "v1/reel_v1.mp4", base / "cuts/take_cut.mp4"
    assert project_fonts(output, source) == expected
    project.write_text("para: demo/taller\n", encoding="utf8")
    assert project_fonts(output, source) == {}
    nested = library.parent / "proyectos/taller/recursos"
    shutil.copytree(library, nested)
    assert project_fonts(output, source) == fonts.load_brand_fonts(nested)
    project.write_text("para: distinto\n", encoding="utf8")
    assert project_fonts(output, source) == {}


def test_shared_captions_emphasize_only_the_selected_concept_and_honor_project_fonts(tmp_path):
    from brand import project_fonts
    from auto_plan import _title, _mixed_caption, MAX_STACK_WIDTH
    from constants import YELLOW, WHITE
    from safe_layout import block_box, intrusions
    from text_layers import WordSpec
    root = Path(__file__).resolve().parents[3]
    destination = root / "3 Edited" / "sin-perfil" / "v1" / "reel_v1.mp4"
    shared = project_fonts(destination, destination)
    assert Path(shared["heavy"]).name == "anton-3d.ttf"
    assert Path(shared["serif"]).name == "fraunces-3d.ttf"
    with fonts.use_brand_fonts(shared):
        title = _title(["¿Qué te piden para *cotizar*?"], 8, mixed=True)
        assert all(word.color == WHITE and word.weight == "regular" for word in title.words[:-1])
        focus = title.words[-1]
        assert (focus.text, focus.weight, focus.color) == ("COTIZAR?", "heavy", YELLOW)
        assert not intrusions(block_box(title))
        pair = _mixed_caption([WordSpec("Inteligencia", 1), WordSpec("artificial", 1.31, YELLOW)],
                              MAX_STACK_WIDTH, "inteligencia artificial")
        assert [(word.text, word.start, word.color) for word in pair] == [
            ("INTELIGENCIA", 1, YELLOW), ("ARTIFICIAL", 1.31, YELLOW)]
    assert fonts.current_brand_fonts() == {}


def test_selective_focus_keeps_each_real_room_readable_without_bright_or_sharp_backgrounds():
    import cv2
    import depth_of_field as focus
    plates = Path(__file__).resolve().parents[3] / "assets" / "guido" / "fondos"
    for name, setting in focus.SETS.items():
        source = cv2.cvtColor(cv2.imread(str(plates / (name + ".png"))), cv2.COLOR_BGR2RGB)
        treated = focus.soften(source, setting)
        stats = focus.check_focus(name, source, treated)
        assert stats["detail"] < 1 and stats["highlights"] < 1 and stats["contrast"] > 0
        with pytest.raises(ValueError, match="detalle"):
            focus.check_focus(name, source, source)
        with pytest.raises(ValueError, match="escenografía"):
            focus.check_focus(name, source, treated * 0)
    assert focus.soften(source).shape == source.shape
