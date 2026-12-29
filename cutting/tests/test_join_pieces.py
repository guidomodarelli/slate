"""Pruebas de la unión de piezas (cutting/join_pieces.py y cutting/piece_join.py).

Correr con el Python del kit (no necesita pytest):  python cutting/tests/test_join_pieces.py

Arman dos piezas sintéticas reales con ffmpeg (video de prueba y un tono, con su lista de cortes, su layout y su
transcripción) en una carpeta temporal, las unen con la herramienta de verdad y miran lo que quedó escrito: el video,
la lista de cortes, el layout y la transcripción del reel. Nada se escribe en «2 Raw» ni en «3 Edited».
"""
import json
import os
import subprocess
import sys
import tempfile
import traceback
import unittest

CUTTING_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, CUTTING_FOLDER)

import cutting_paths  # noqa: E402,F401
from checks import load_cuts_manifest, probe_video  # noqa: E402
from cli_common import use_utf8_output  # noqa: E402
from reel_contracts import video_digest  # noqa: E402
from layout_checks import load_layout  # noqa: E402
from piece_join import JoinError, join_pieces, probe_piece, renumber_id  # noqa: E402
from reel_contracts import (LAYOUT_SCHEMA, MANIFEST_PIECE_DURATION_KEY, MANIFEST_PIECES_KEY, MANIFEST_SEGMENTS_KEY,  # noqa: E402
                            MANIFEST_SOURCE_KEY, MANIFEST_TRANSCRIPTION_KEY, MANIFEST_UNVERIFIABLE_KEY,
                            cut_times_in_video, is_multi_source_manifest, text_block_of)
from thresholds import FFMPEG  # noqa: E402

use_utf8_output()

PROGRAM = os.path.join(CUTTING_FOLDER, "join_pieces.py")
FPS = 25
SIZE = (216, 384)
HOOK_FRAMES, BODY_FRAMES = 30, 45          # 1,2 s y 1,8 s
RAW_SEGMENTS = {"hook": [[0.1, 1.3]], "body": [[2.0, 2.9], [3.3, 4.2]]}


def _make_video(path, frames, frequency):
    seconds = frames / FPS
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={SIZE[0]}x{SIZE[1]}:rate={FPS}",
                    "-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate=48000", "-t", f"{seconds:.3f}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], check=True)


def _write(path, data):
    with open(path, "w", encoding="utf-8") as output_file:
        json.dump(data, output_file, ensure_ascii=False)


def _layout(video, frames, text_number, with_eyes=True):
    face = {"id": "face", "kind": "face", "label": "cara", "boxes": [[0, 60, 80, 150, 200], [frames - 1, 62, 80, 152, 200]]}
    if with_eyes:
        face["eyes"] = [[0, 105, 120], [frames - 1, 107, 121]]
    text_id = f"text-{text_number:04d}"
    return {"schema": LAYOUT_SCHEMA, "size": list(SIZE), "fps": FPS, "frame_count": frames,
            "video_sha256": video_digest(video), "camera_motion": True, "transition_times": [],
            "elements": [face,
                         {"id": f"{text_id}-01", "kind": "text", "label": "HOLA", "boxes": [[2, 20, 300, 120, 340]],
                          "weight": "heavy", "accent": True, "behind_person": True, "visible": [[2, 0.9]]},
                         {"id": f"{text_id}-01-front", "kind": "text", "label": "HOLA", "boxes": [[3, 20, 300, 120, 340]],
                          "weight": "heavy", "unmasked_of": f"{text_id}-01"},
                         {"id": "pixel-prop-0007", "kind": "graphic", "label": "objeto pixel «report»",
                          "boxes": [[4, 10, 10, 50, 60]]}]}


def _make_project(folder, body_source="raw.mp4", with_layout=True):
    """Dos piezas (pieces/hook_v1.mp4 y pieces/body_v1.mp4) con lo que deja el motor al lado, como en un proyecto."""
    pieces = os.path.join(folder, "pieces")
    os.makedirs(pieces, exist_ok=True)
    open(os.path.join(folder, "raw.mp4"), "wb").close()
    open(os.path.join(folder, "other_raw.mp4"), "wb").close()
    paths = {}
    for name, frames, frequency, source in (("hook", HOOK_FRAMES, 330, "raw.mp4"), ("body", BODY_FRAMES, 550, body_source)):
        video = os.path.join(pieces, f"{name}_v1.mp4")
        _make_video(video, frames, frequency)
        transcription = os.path.splitext(source)[0] + ".words.json"
        _write(os.path.join(pieces, f"{name}_v1.cuts.json"),
               {MANIFEST_SOURCE_KEY: f"../{source}", MANIFEST_TRANSCRIPTION_KEY: f"../{transcription}",
                MANIFEST_SEGMENTS_KEY: RAW_SEGMENTS[name]})
        if with_layout:
            _write(os.path.join(pieces, f"{name}_v1.layout.json"), _layout(video, frames, 3 if name == "hook" else 1))
            _sound_record(video, [])
        _write(os.path.join(folder, f"{name}_cut.words.json"),
               [{"word": f"{name}uno", "start": 0.1, "end": 0.5, "conf": 0.9},
                {"word": f"{name}dos", "start": 0.6, "end": 1.0}])
        paths[name] = video
    return paths


def _spoken_pieces(root, *, separate=False, generated=False, choose_hook=False, hook_gain=0):
    """Create real isolated tracks and their AAC exports from two different harmonics."""
    from pathlib import Path
    from studio_audio import prepare_voice
    from studio_lock import remember_selection
    from voice_origin import processed_path, studio_path, voice_sources

    paths = _make_project(root, "other_raw.mp4" if separate else "raw.mp4")
    _make_video(root / "raw.mp4", FPS * 5, 320)
    _make_video(root / "other_raw.mp4", FPS * 5, 490)
    other = "generada" if generated else "real"
    (root / "project.txt").write_text(f"voz: real | {video_digest(root / 'raw.mp4')}\n"
                                      f"voz: {other} | {video_digest(root / 'other_raw.mp4')}\n")
    for index, (part, path) in enumerate(paths.items()):
        video = Path(path)
        frames = HOOK_FRAMES if part == "hook" else BODY_FRAMES
        cut = video.with_suffix(".wav")
        words = video.with_suffix(".words.json")
        words.write_bytes((root / f"{part}_cut.words.json").read_bytes())
        tone = f"0.11*sin(2*PI*{211 + index * 123}*t)+0.03*sin(2*PI*1881*t)"
        subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"aevalsrc={tone}:s=48000:d={frames / FPS}",
                        "-c:a", "pcm_s16le", str(cut)], check=True)
        if part == "hook" and hook_gain:
            quiet = video.with_name("quiet.wav")
            subprocess.run([FFMPEG, "-v", "error", "-i", str(cut), "-af", f"volume=-{hook_gain}dB",
                            str(quiet)], check=True)
            quiet.replace(cut)
        if choose_hook and part == "hook":
            isolated = root / "demo.wav"
            brighter = tone.replace("0.03*", "0.04*")
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"aevalsrc={brighter}:s=48000:d={frames / FPS}",
                            "-c:a", "pcm_s16le", str(isolated)], check=True)
            lock = remember_selection(video, cut, voice_sources(cut, video), words, isolated, video_digest(isolated))
            with (root / "project.txt").open("a") as metadata:
                metadata.write(lock + "\n")
        dialogue = prepare_voice(cut, video, words)
        prepared = studio_path(video) if dialogue.master_digest else processed_path(video) if dialogue.all_human else cut
        encoded = video.with_name(part + "_mixed.mp4")
        normalization = ["-af", f"volume={hook_gain}dB"] if part == "hook" and hook_gain else []
        subprocess.run([FFMPEG, "-v", "error", "-i", path, "-i", str(prepared),
                        "-map", "0:v", "-map", "1:a", *normalization, "-c:v", "copy", "-c:a", "aac", str(encoded)], check=True)
        encoded.replace(video)
        _write(video.with_suffix(".layout.json"), _layout(path, frames, index + 1))
        _sound_record(path, [])
        report = video.with_suffix(".sound.json")
        _write(report, {**json.loads(report.read_text()), **dialogue.record()})
    return list(paths.values())


def test_join_keeps_each_studio_reference_and_rechecks_the_encoded_reel():
    from pathlib import Path
    from sound_checks import voice_record
    from studio_lock import verify_narration
    from studio_match import verify_mix
    from studio_voice import decode_audio
    from voice_origin import PROCESSED_DIGEST, VOICE_RECORD, processed_path
    import numpy as np

    for separate in (False, True):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pieces = _spoken_pieces(root, separate=separate)
            reel = root / "h1" / "v1" / "reel_h1_v1.mp4"
            join_pieces(pieces, str(reel))
            record = voice_record(reel)
            reference = verify_narration(reel, record, True)
            assert record[PROCESSED_DIGEST] == video_digest(reference)
            assert len(record[VOICE_RECORD]) == (2 if separate else 1)
            expected = np.concatenate([decode_audio(processed_path(path)) for path in pieces])
            np.testing.assert_array_equal(decode_audio(reference), expected)
            assert verify_mix(reel, reference) > 0
            before = reel.read_bytes()
            processed_path(pieces[1]).write_bytes(processed_path(pieces[0]).read_bytes())
            with unittest.TestCase().assertRaisesRegex(JoinError, "pista aislada"):
                join_pieces(pieces, str(reel), force=True)
            assert reel.read_bytes() == before
            assert video_digest(reference) == record[PROCESSED_DIGEST]


def test_join_preserves_separate_normalization_for_quiet_source_even_with_one_recording():
    from pathlib import Path
    import numpy as np
    from sound_checks import voice_record
    from studio_lock import verify_narration
    from studio_match import verify_mix
    from studio_voice import decode_audio
    from voice_origin import processed_path

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        pieces = _spoken_pieces(root, hook_gain=12)
        for piece in pieces:
            assert verify_mix(piece, processed_path(piece)) > 0
        reel = root / "v1" / "reel_v1.mp4"
        join_pieces(pieces, str(reel))
        reference = verify_narration(reel, voice_record(reel), True)
        assert verify_mix(reel, reference) > 0
        samples = decode_audio(reference)
        split = round(HOOK_FRAMES / FPS * 48000)
        assert abs(20 * np.log10(np.std(samples[:split]) / np.std(samples[split:]))) < .3
        # A new local dropout must still be caught after the normalizations.
        broken = root / "dropout.wav"
        subprocess.run([FFMPEG, "-v", "error", "-i", str(reel), "-af",
                        "volume=enable='between(t,2.0,2.7)':volume=0.22", str(broken)], check=True)
        with unittest.TestCase().assertRaisesRegex(ValueError, "nivel"):
            verify_mix(broken, reference)


def test_join_does_not_treat_a_generated_body_as_human():
    from pathlib import Path
    from sound_checks import voice_record
    from studio_lock import verify_narration
    from studio_match import verify_mix
    from voice_origin import STUDIO, UNCHANGED, VOICE_RECORD

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        pieces = _spoken_pieces(root, separate=True, generated=True)
        reel = root / "h2" / "v1" / "reel_h2_v1.mp4"
        join_pieces(pieces, str(reel))
        record = voice_record(reel)
        assert [part["treatment"] for part in record[VOICE_RECORD]] == [STUDIO, UNCHANGED]
        assert verify_mix(reel, verify_narration(reel, record, True)) > 0


def test_a_join_validates_the_spoken_hook_and_binds_captions_before_checking_voice():
    from pathlib import Path
    from sound_checks import voice_record
    from studio_lock import verify_narration
    from studio_match import verify_mix
    from visual_narrative.accessibility import captions_path, verify_subtitles
    from visual_narrative.plan import story_path
    from voice_origin import processed_path

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        pieces = _spoken_pieces(root)
        reel = root / "v1" / "reel_v1.mp4"
        reel.parent.mkdir()
        template = Path(CUTTING_FOLDER).parent / "plantillas" / "relato.json"
        story = json.loads(template.read_text(encoding="utf-8"))
        story["scenes"] = [dict(story["scenes"][0], until=3)]
        _write(story_path(reel), story)
        with unittest.TestCase().assertRaisesRegex(JoinError, "gancho verbal"):
            join_pieces(pieces, str(reel))
        assert not reel.exists() and not processed_path(reel).exists() and not captions_path(reel).exists()
        story["hooks"][0]["spoken"] = "hookuno hookdos"
        _write(story_path(reel), story)
        result = join_pieces(pieces, str(reel))
        transcript = json.loads(Path(result.words).read_text())
        verify_subtitles(captions_path(reel).read_text(), transcript, result.duration)
        stream = subprocess.check_output([FFMPEG, "-v", "error", "-i", str(reel), "-map", "0:s:0", "-f", "srt", "-"])
        verify_subtitles(stream.decode(), transcript, result.duration)
        assert verify_mix(reel, verify_narration(reel, voice_record(reel), True)) > 0


def test_join_keeps_the_selected_hook_and_rejects_a_substituted_master():
    from pathlib import Path
    from reel_contracts import JOINED_PIECES_KEY
    from sound_checks import voice_record
    from studio_lock import verify_narration
    from voice_origin import MASTER_DIGEST, PROCESSED_DIGEST, processed_path, studio_path

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        pieces = _spoken_pieces(root, choose_hook=True)
        reel = root / "v1" / "reel_v1.mp4"
        result = join_pieces(pieces, str(reel))
        evidence = load_cuts_manifest(result.cuts)[JOINED_PIECES_KEY]
        master = studio_path(pieces[0])
        assert evidence[0][MASTER_DIGEST] == video_digest(master)
        assert evidence[1][PROCESSED_DIGEST] == video_digest(processed_path(pieces[1]))
        assert verify_narration(reel, voice_record(reel), True) == processed_path(reel)
        rejected = root / "v2" / "reel_v2.mp4"
        body_words = str(Path(pieces[1]).with_suffix(".words.json"))
        with unittest.TestCase().assertRaisesRegex(JoinError, "transcripción"):
            join_pieces(pieces, str(rejected), words_paths=[body_words, body_words])
        assert not rejected.exists() and not processed_path(rejected).exists()
        master.write_bytes(b"Replaced after listening")
        with unittest.TestCase().assertRaisesRegex(JoinError, "máster"):
            join_pieces(pieces, str(rejected))
        assert not rejected.exists() and not processed_path(rejected).exists()


def test_public_join_checks_a_real_studio_track_without_kinetic_reports():
    from pathlib import Path
    from reel_contracts import has_kinetic_record
    from sound_checks import voice_record
    from studio_lock import verify_narration
    from studio_match import verify_mix
    from voice_origin import processed_path

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        sources = _make_project(root, with_layout=False)
        raw = root / "raw.mp4"
        _make_video(raw, FPS * 5, 317)
        (root / "project.txt").write_text(f"para: prueba\nvoz: real | {video_digest(raw)}\n")
        videos = []
        config = root / "config.json"
        for name, source in sources.items():
            output = root / "pieces" / "v1" / f"{name}_v1.mp4"
            _write(config, dict(input=source, output=str(output), format="vertical", words=str(root / f"{name}_cut.words.json")))
            subprocess.run([sys.executable, os.path.expanduser("~/ekia/tools/reel.py"), str(config)], check=True,
                           env={**os.environ, "EKIA_SLATE_WORKSPACE": os.path.dirname(CUTTING_FOLDER)})
            _write(output.with_suffix(".cuts.json"),
                   {MANIFEST_SOURCE_KEY: "../../raw.mp4", MANIFEST_TRANSCRIPTION_KEY: "../../raw.words.json",
                    MANIFEST_SEGMENTS_KEY: RAW_SEGMENTS[name]})
            videos.append(str(output))
        reel = root / "v1" / "reel_v1.mp4"
        join_pieces(videos, str(reel))
        assert not has_kinetic_record(reel)
        reference = verify_narration(reel, voice_record(reel), True)
        assert reference == processed_path(reel) and verify_mix(reel, reference) > 0


def test_renumber_id_keeps_text_blocks_apart():
    assert renumber_id("text-0003-02", 1) == "text-0003-02"
    assert renumber_id("text-0003-02", 2) == "text-20003-02"
    assert text_block_of(renumber_id("text-0003-02", 2)) == "text-20003"
    assert renumber_id("analysis-scene-04043-card-1", 3) == "analysis-scene-304043-card-1"
    assert renumber_id("face", 2) == "face"
    assert renumber_id("weird", 2) == "p2-weird"


def _render_public_pieces(folder, orientation):
    paths = _make_project(folder, with_layout=False)
    config = os.path.join(folder, "config.json")
    videos = []
    for name in ("hook", "body"):
        path = os.path.join(folder, name + ".mp4")
        videos.append(path)
        _write(config, dict(input=paths[name], output=path, format=orientation,
                            words=os.path.join(folder, name + "_cut.words.json")))
        subprocess.run([sys.executable, os.path.expanduser("~/ekia/tools/reel.py"), config], check=True)
        _write(os.path.splitext(path)[0] + ".cuts.json", {MANIFEST_UNVERIFIABLE_KEY: "Prueba de unión"})
    return videos


def test_public_piece_findings_block_join_and_delivery():
    from checks import verify_reel
    with tempfile.TemporaryDirectory() as folder:
        videos = _render_public_pieces(folder, "vertical")
        output = os.path.join(folder, "joined.mp4")

        def read_report(name):
            with open(os.path.join(folder, name + ".editorial.json"), encoding="utf-8") as report_file:
                return json.load(report_file)

        def without_layer(report, layer):
            reduced = dict(report, events=[event for event in report["events"] if event["layer"] != layer],
                           boxes=[box for box in report["boxes"] if box["layer"] != layer])
            if layer == "camera":
                reduced.pop("camera_motion")
            reduced["issues"] = [{"code": "missing_layer", "severity": "error", "message": f"Falta {layer}"}]
            return reduced

        hook_path = os.path.join(folder, "hook.editorial.json")
        body_path = os.path.join(folder, "body.editorial.json")
        hook = without_layer(read_report("hook"), "camera")
        body = without_layer(read_report("body"), "graphic")
        _write(hook_path, hook)
        _write(body_path, body)
        join_pieces(videos, output)
        results, _ = verify_reel(output, director_sheets=False)
        checks = [result for result in results if result.name == "Capas"]
        assert checks and all(result.status == "ok" for result in checks), (
            f"ERROR: se rechazaron capas repartidas ({checks}). POR QUÉ: el gancho tiene el gráfico y el cuerpo "
            "la cámara. CÓMO: revisá la unión en verification/editorial_checks.py.")

        def assert_blocked(name, message):
            rejected = os.path.join(folder, "rejected.mp4")
            try:
                join_pieces(videos, rejected)
            except JoinError as error:
                assert message in str(error) and not os.path.exists(rejected), (
                    f"ERROR: fallo inesperado al unir con {name} ({error}). POR QUÉ: se necesita el motivo "
                    "concreto sin dejar un archivo inválido. CÓMO: comprobá las piezas en cutting/piece_join.py "
                    "antes de publicar la unión.")
            else:
                raise AssertionError(f"ERROR: se aceptó {name}. POR QUÉ: falta evidencia de la entrega. "
                                     "CÓMO: revisá las capas y los errores locales en verification/editorial_checks.py.")
            results, _ = verify_reel(output, director_sheets=False)
            assert any(result.name == "Capas" and result.status == "error" and message in result.detail
                       for result in results), (
                f"ERROR: pasó la entrega con {name}. POR QUÉ: el informe puede cambiar después de unir. "
                "CÓMO: verificá las piezas al entregar en verification/checks.py.")

        _write(hook_path, without_layer(hook, "graphic"))
        assert_blocked("gráfico ausente de la unión", "gráfico")
        _write(hook_path, hook)
        _write(body_path, dict(body, camera_motion=False))
        assert_blocked("cámara anunciada sin movimiento", "cámara")
        _write(body_path, dict(body, audio=dict(body["audio"], sfx_over_voice_db=1)))
        assert_blocked("mezcla por encima de la voz", "voz")
        _write(body_path, without_layer(body, "text"))
        assert_blocked("diálogo sin subtítulos", "palabras")
        _write(body_path, body)
        _write(hook_path, dict(hook, boxes=[box for box in hook["boxes"] if box["layer"] != "graphic"]))
        assert_blocked("gráfico previsto sin dibujo", "dibujo")


def test_nested_join_rechecks_original_reports_at_join_and_upload():
    from pre_upload_hook import EXIT_ALLOW, EXIT_BLOCK, run
    with tempfile.TemporaryDirectory() as folder:
        originals = _render_public_pieces(folder, "horizontal")
        intermediate = os.path.join(folder, "parts", "first.mp4")
        output = os.path.join(folder, "deliveries", "final.mp4")
        join_pieces(originals, intermediate)
        join_pieces([intermediate, intermediate], output)

        def upload():
            return run({"tool_name": "Bash", "cwd": folder,
                        "tool_input": {"command": f'python ~/ekia/tools/reloop.py upload "{output}"'}})

        status, message = upload()
        assert (status, message) == (EXIT_ALLOW, ""), (
            f"ERROR: se bloqueó una pieza reutilizada ({message}). POR QUÉ: puede aparecer en dos ramas sin "
            "formar un ciclo. CÓMO: distinguí listas activas y recorridas en verification/editorial_checks.py.")
        report_path = os.path.join(folder, "hook.editorial.json")
        with open(report_path, encoding="utf-8") as report_file:
            report = json.load(report_file)
        _write(report_path, dict(report, camera_motion=False))
        rejected = os.path.join(folder, "rejected.mp4")
        try:
            join_pieces([intermediate, intermediate], rejected)
        except JoinError as error:
            assert "cámara" in str(error) and not os.path.exists(rejected), (
                f"ERROR: rechazo inesperado de la unión anidada ({error}). POR QUÉ: debe identificar la cámara "
                "sin movimiento antes de crear el archivo. CÓMO: revisá check_joined_editorial en "
                "verification/editorial_checks.py.")
        else:
            raise AssertionError("ERROR: se aceptó una cámara sin movimiento en una pieza anidada. "
                                 "POR QUÉ: el informe original cambió. CÓMO: recorré las listas de piezas "
                                 "en verification/editorial_checks.py antes de unir.")
        status, message = upload()
        assert status == EXIT_BLOCK and "cámara" in message, (
            f"ERROR: el hook no informó la cámara sin movimiento ({message}). POR QUÉ: el plan de la pieza "
            "ya no coincide con el render. CÓMO: recorré la lista intermedia en verification/editorial_checks.py.")
        os.remove(report_path)
        status, message = upload()
        assert status == EXIT_BLOCK and "hook.editorial.json" in message, (
            f"ERROR: el hook omitió el informe eliminado ({message}). POR QUÉ: se perdió la evidencia del gancho. "
            "CÓMO: revisá la ruta al informe original en verification/editorial_checks.py.")


def test_nested_join_rejects_missing_intermediate_list_and_cycles():
    from pre_upload_hook import EXIT_BLOCK, run
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder, with_layout=False)
        intermediate = os.path.join(folder, "first.mp4")
        output = os.path.join(folder, "final.mp4")
        join_pieces(list(paths.values()), intermediate)
        join_pieces([intermediate, paths["body"]], output)
        first_list = os.path.join(folder, "first.cuts.json")
        os.remove(first_list)
        statuses = []
        for expected in ("first.cuts.json", "ciclo"):
            if expected == "ciclo":
                _write(first_list, {MANIFEST_UNVERIFIABLE_KEY: "Prueba de ciclo",
                                    "piezas_unidas": [{"video": "final.mp4", "lista": "./final.cuts.json"}]})
            status, message = run({"tool_name": "Bash", "cwd": folder,
                                   "tool_input": {"command": f'python ~/ekia/tools/reloop.py upload "{output}"'}})
            statuses.append((status, expected in message))
        assert statuses == [(EXIT_BLOCK, True), (EXIT_BLOCK, True)], (
            f"ERROR: pasaron listas ausentes o cíclicas ({statuses}). POR QUÉ: se omiten controles de las piezas. "
            "CÓMO: validá las referencias en verification/editorial_checks.py.")


def test_non_reel_hook_blocks_a_missing_piece_report():
    with tempfile.TemporaryDirectory() as folder:
        from pre_upload_hook import EXIT_BLOCK, run
        paths = _make_project(folder, with_layout=False)
        output = os.path.join(folder, "joined.mp4")
        join_pieces(list(paths.values()), output)
        cuts_path = os.path.join(folder, "joined.cuts.json")
        with open(cuts_path, encoding="utf-8") as cuts_file:
            cuts = json.load(cuts_file)
        cuts["piezas_unidas"][0]["editorial"] = True
        _write(cuts_path, cuts)
        status, message = run({"tool_name": "Bash", "cwd": folder,
                               "tool_input": {"command": f'python ~/ekia/tools/reloop.py upload "{output}"'}})
        assert status == EXIT_BLOCK and "hook_v1" in message, (
            "ERROR: la subida omitió la pieza sin informe. POR QUÉ: también se unen videos de otros formatos. "
            "CÓMO: revisá la lista de piezas en verification/pre_upload_hook.py.")


def test_same_source_rounding_never_moves_the_effects_away_from_the_cuts():
    from piece_join import merge_cuts
    from reel_contracts import cut_times_in_video
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        piece = paths["hook"]
        _write(os.path.splitext(piece)[0] + ".cuts.json",
               {MANIFEST_SOURCE_KEY: "../raw.mp4", MANIFEST_TRANSCRIPTION_KEY: "../raw.words.json",
                MANIFEST_SEGMENTS_KEY: [[0, 62 / 60]]})
        manifest, _ = merge_cuts([piece] * 7, os.path.join(folder, "final.mp4"), [1.0] * 7)
        assert cut_times_in_video(manifest) == [1, 2, 3, 4, 5, 6]


def test_join_verifies_each_piece_and_rebases_transition_times():
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        for name, frames in (("hook", HOOK_FRAMES), ("body", BODY_FRAMES)):
            layout = dict(_layout(paths[name], frames, 1), transition_times=[0.25], hyperframes=True)
            layout["elements"][0]["secondary_face_frames"] = [[0]]
            layout["blender_frames"] = {name: [0, 1]}
            _write(os.path.splitext(paths[name])[0] + ".layout.json", layout)
        output = os.path.join(folder, "final.mp4")
        pieces = [paths["hook"], paths["body"]]
        joined = load_layout(join_pieces(pieces, output).layout)
        assert joined.video_digest == video_digest(output)
        assert joined.transitions == (0.25, HOOK_FRAMES / FPS + 0.25)
        assert joined.hyperframes
        assert {name: list(frames) for name, frames in joined.blender.items()} == {
            "hook": [0, 1], "body": [HOOK_FRAMES, HOOK_FRAMES + 1]}
        face = next(element for element in joined.elements if element.kind == "face")
        assert face.secondary_face_frames == {0, HOOK_FRAMES}
        layout["hyperframes"] = False
        _write(os.path.splitext(paths["body"])[0] + ".layout.json", layout)
        mixed = join_pieces(pieces, os.path.join(folder, "mixed.mp4"))
        assert not load_layout(mixed.layout).hyperframes
        with open(os.path.join(folder, "final.sound.json"), encoding="utf-8") as mix_file:
            assert "light_leaks" not in json.load(mix_file)
        layout["blender_frames"] = {"hook": [0, 1]}
        _write(os.path.splitext(paths["body"])[0] + ".layout.json", layout)
        with unittest.TestCase().assertRaisesRegex(JoinError, "Se repite.*hook"):
            join_pieces(pieces, os.path.join(folder, "repeated.mp4"))
        layout["blender_frames"] = {"body": [0, 1]}
        layout["video_sha256"] = video_digest(output)
        _write(os.path.splitext(paths["body"])[0] + ".layout.json", layout)
        try:
            join_pieces(pieces, os.path.join(folder, "rejected.mp4"))
        except JoinError as error:
            assert "otra exportación" in str(error)
        else:
            raise AssertionError("Una pieza con informes ajenos no debe producir un MP4 con huella válida.")


def test_join_refuses_retired_or_incomplete_kinetic_layouts_before_writing_a_video():
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        for field in ("schema", "camera_motion", "video_sha256", "transition_times"):
            for name, frames in (("hook", HOOK_FRAMES), ("body", BODY_FRAMES)):
                layout = _layout(paths[name], frames, 1)
                if field == "schema":
                    layout[field] = "slate.reel_layout/1"
                elif name == "hook":
                    layout.pop(field)
                _write(os.path.splitext(paths[name])[0] + ".layout.json", layout)
            output = os.path.join(folder, "joined.mp4")
            try:
                join_pieces(list(paths.values()), output)
            except JoinError as error:
                assert field in str(error) and "hook" in str(error), error
            else:
                raise AssertionError(f"Se unieron piezas con {field} inválido")
            assert not os.path.exists(output)


def test_camera_in_one_piece_counts_for_the_final_cut():
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        for name, frames in (("hook", HOOK_FRAMES), ("body", BODY_FRAMES)):
            layout = dict(_layout(paths[name], frames, 1), camera_motion=name == "body")
            _write(os.path.splitext(paths[name])[0] + ".layout.json", layout)
        output = os.path.join(folder, "final.mp4")
        result = join_pieces([paths["hook"], paths["body"]], output)
        with open(result.layout, encoding="utf-8") as layout_file:
            assert json.load(layout_file).get("camera_motion") is True, (
                "ERROR: la unión perdió la cámara del cuerpo. POR QUÉ: el gancho puede ir quieto. "
                "CÓMO: conservá el movimiento al unir layouts en cutting/piece_join.py.")


def test_joins_video_cuts_layout_and_words():
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        reel = os.path.join(folder, "reel_h1_v1.mp4")
        steps = []
        result = join_pieces([paths["hook"], paths["body"]], reel,
                             [os.path.join(folder, "hook_cut.words.json"), os.path.join(folder, "body_cut.words.json")],
                             on_step=steps.append)
        assert steps == ["Revisando las piezas", "Uniendo el video y el sonido",
                         "Guardando la lista de cortes, el layout y la transcripción"], steps
        assert result.warnings == [], result.warnings
        # el video: un cuadro por cada cuadro de las piezas, con sonido
        assert probe_piece(reel).frames == HOOK_FRAMES + BODY_FRAMES
        info = probe_video(reel)
        assert info["has_audio"] and (info["width"], info["height"]) == SIZE
        # la lista de cortes: los tramos de las dos piezas, con las rutas relativas al reel
        manifest = load_cuts_manifest(result.cuts)
        assert manifest[MANIFEST_SEGMENTS_KEY] == RAW_SEGMENTS["hook"] + RAW_SEGMENTS["body"]
        assert manifest[MANIFEST_SOURCE_KEY] == "raw.mp4" and manifest[MANIFEST_TRANSCRIPTION_KEY] == "raw.words.json"
        # el layout: lo lee el verificador; la cara es una sola y lo del cuerpo va corrido HOOK_FRAMES cuadros
        layout = load_layout(result.layout)
        assert layout.frame_count == HOOK_FRAMES + BODY_FRAMES
        by_id = {element.id: element for element in layout.elements}
        faces = [element for element in layout.elements if element.kind == "face"]
        assert len(faces) == 1 and sorted(faces[0].boxes) == [0, HOOK_FRAMES - 1, HOOK_FRAMES, HOOK_FRAMES + BODY_FRAMES - 1]
        assert sorted(faces[0].eyes) == [0, HOOK_FRAMES - 1, HOOK_FRAMES, HOOK_FRAMES + BODY_FRAMES - 1]
        assert list(by_id["text-0003-01"].boxes) == [2]
        assert list(by_id["text-20001-01"].boxes) == [HOOK_FRAMES + 2]
        assert by_id["text-20001-01"].visible == {HOOK_FRAMES + 2: 0.9}
        assert by_id["text-20001-01-front"].unmasked_of == "text-20001-01"
        assert list(by_id["pixel-prop-20007"].boxes) == [HOOK_FRAMES + 4]
        # la transcripción: las palabras del cuerpo empiezan donde termina el gancho
        with open(result.words, encoding="utf-8") as words_file:
            words = json.load(words_file)
        assert [word["word"] for word in words] == ["hookuno", "hookdos", "bodyuno", "bodydos"]
        assert abs(words[2]["start"] - (HOOK_FRAMES / FPS + 0.1)) < 0.011 and words[0]["conf"] == 0.9
        # nada a medias al lado del reel
        assert not [name for name in os.listdir(folder) if name.endswith(".tmp")]



def _sound_record(piece_path, effects, light_leaks=(), music=()):
    """music: (file, start, end, above_voice_db) for each background track of the piece."""
    from reel_contracts import SOUND_SCHEMA, SOUND_SUFFIX, companion_path
    _write(companion_path(piece_path, SOUND_SUFFIX),
           {"schema": SOUND_SCHEMA, "video_sha256": video_digest(piece_path), "speech_overlaps": [],
            "voice_reference_dbfs": -30.0,
            **({"light_leaks": list(light_leaks)} if light_leaks else {}),
            "effects": [{"time": time, "kind": kind, "family": family, "level": level, "above_voice_db": above}
                        for time, kind, family, level, above in effects],
            "music": [{"file": file, "start": start, "end": end, "level_db": -20.0, "above_voice_db": above,
                       "pause_above_voice_db": None} for file, start, end, above in music]})


def test_each_piece_keeps_its_own_tap_group_and_collisions_still_cross_the_cut():
    from fractions import Fraction
    from kinetic_audio import RecordedCue, timing_warnings, ungrouped_bursts
    from piece_join import merge_sound_records, PieceVideo
    from reel_contracts import SOUND_SCHEMA, SOUND_SUFFIX, companion_path

    with tempfile.TemporaryDirectory() as folder:
        pieces = []
        for name in ("hook", "body"):
            path = os.path.join(folder, name + ".mp4")
            effects = [{"time": time, "gesture": "lista", "kind": "click", "level": "subtle",
                        "family": "interface", "above_voice_db": -12} for time in (.2, .5, .8)]
            open(path, "xb").close()
            _write(companion_path(path, SOUND_SUFFIX), {"schema": SOUND_SCHEMA, "video_sha256": video_digest(path),
                                                       "speech_overlaps": [], "effects": effects,
                                                       "voice_reference_dbfs": -30, "music": []})
            pieces.append(PieceVideo(path, 1080, 1920, Fraction(25), 75, True))

        def joined(sequence):
            return [RecordedCue.from_record(event) for event in merge_sound_records(sequence)["effects"]]

        cues = joined(pieces)
        assert [cue.time for cue in cues] == [.2, .5, .8, 3.2, 3.5, 3.8]
        assert not list(timing_warnings(cues))
        assert not list(ungrouped_bursts(cues, 1))
        assert not list(timing_warnings(joined([pieces[0], pieces[0]])))
        first = PieceVideo(pieces[0].path, 1080, 1920, Fraction(25), 25, True)
        close = joined([first, pieces[1]])
        assert list(timing_warnings(close))
        assert list(ungrouped_bursts(close, 1)) == [(.5, 1.2), (.8, 1.5)]


def test_local_speech_overlap_follows_each_piece_when_joined():
    from fractions import Fraction
    from piece_join import merge_sound_records, PieceVideo
    from reel_contracts import SOUND_SCHEMA, SOUND_SUFFIX, companion_path

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "body.mp4")
        peak = {"time": .45, "effects_above_speech_db": -1.5, "start": .4, "end": .52, "window_db": [-1.5] * 8}
        open(path, "xb").close()
        _write(companion_path(path, SOUND_SUFFIX), {"schema": SOUND_SCHEMA, "video_sha256": video_digest(path),
                                                   "speech_overlaps": [peak]})
        piece = PieceVideo(path, 1080, 1920, Fraction(25), 32, True)
        assert merge_sound_records([piece, piece])["speech_overlaps"] == [peak, {**peak, "time": 1.73, "start": 1.68, "end": 1.8}]


def test_joins_the_sound_records_so_the_verifier_sees_the_whole_reel():
    """El registro de sonido del motor (<pieza>.sound.json) se une como el layout: los efectos y destellos del cuerpo
    van corridos a donde empieza en el reel. Así el verificador ve dos «boom» pegados en la unión (el del final del
    gancho y el del principio del cuerpo), que en cada pieza por separado no se ven."""
    from reel_contracts import SOUND_SUFFIX, companion_path
    from sound_checks import check_sound
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        _sound_record(paths["hook"], [(0.3, "pop", "interface", "subtle", -18.0), (1.1, "impact", "accent", "strong", 0.0)],
                      music=[("tema.mp3", 0.0, 1.2, -20.0)])
        _sound_record(paths["body"], [(0.2, "whoosh", "accent", "medium", -6.0)], light_leaks=[0.0],
                      music=[("tema.mp3", 0.0, 1.8, -12.0)])
        reel = os.path.join(folder, "reel_h1_v1.mp4")
        result = join_pieces([paths["hook"], paths["body"]], reel)
        assert not [warning for warning in result.warnings if "sonido" in warning], result.warnings
        with open(companion_path(reel, SOUND_SUFFIX), encoding="utf-8") as record_file:
            record = json.load(record_file)
        hook_seconds = HOOK_FRAMES / FPS
        assert [effect["time"] for effect in record["effects"]] == [0.3, 1.1, round(0.2 + hook_seconds, 3)]
        assert record["light_leaks"] == [round(hook_seconds, 3)]
        assert [(track["start"], track["end"], track["above_voice_db"]) for track in record["music"]] == [
            (0.0, 1.2, -20.0), (round(hook_seconds, 3), round(1.8 + hook_seconds, 3), -12.0)], record["music"]
        statuses = {check.name: check.status for check in check_sound(reel)}
        assert statuses["Booms"] == "error" and statuses["Destellos"] == "error", statuses
        assert statuses["Música"] == "error", "la música del cuerpo, muy alta, se ve en el reel unido"


def test_incomplete_kinetic_reports_cannot_be_dropped_during_a_join():
    from reel_contracts import LAYOUT_SUFFIX, SOUND_SUFFIX, companion_path

    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        reel = os.path.join(folder, "reel.mp4")
        for suffix in (SOUND_SUFFIX, LAYOUT_SUFFIX):
            os.remove(companion_path(paths["hook"], suffix))
            try:
                join_pieces([paths["hook"], paths["body"]], reel)
            except JoinError as error:
                assert "hook_v1" + suffix in str(error), error
            else:
                raise AssertionError(f"Se publicó un reel con un informe {suffix} incompleto")
            assert not os.path.exists(reel)
            _sound_record(paths["hook"], [])

QUIET_HOOK_DB, LOUD_BODY_DB = -32, -22     # el cuerpo suena 10 dB más fuerte que el gancho
# Una voz de prueba: un tono parejo con un golpe corto (como una «p») cada 0,3 s, muy por encima de su volumen. Con
# picos así, la pasada única de antes quedaba lejos de -14
VOICE_WITH_PEAKS = "aevalsrc='0.5*sin(2*PI*440*t)+20*lt(mod(t,0.3),0.002)*sin(2*PI*1500*t)':s=48000"


def _louder_body(paths):
    """Rehace las piezas con el gancho bajo y el cuerpo 10 dB más fuerte (los dos muy por debajo de -14 LUFS)."""
    for name, frames, gain in (("hook", HOOK_FRAMES, QUIET_HOOK_DB), ("body", BODY_FRAMES, LOUD_BODY_DB)):
        seconds = frames / FPS
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={SIZE[0]}x{SIZE[1]}:rate={FPS}",
                        "-f", "lavfi", "-i", VOICE_WITH_PEAKS, "-t", f"{seconds:.3f}",
                        "-af", f"volume={gain}dB", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                        paths[name]], check=True)


def _tone_db(samples, window=480):
    """El nivel del tono, sin los golpes: la mediana del volumen eficaz en ventanas de 10 ms (los golpes y lo que el
    limitador tarda en soltar caen en pocas ventanas)."""
    import numpy as np
    windows = samples[:len(samples) // window * window].reshape(-1, window)
    return 20 * np.log10(np.median(np.sqrt(np.mean(np.square(windows), axis=1))))


def test_the_joined_reel_is_at_minus_14_with_one_fixed_gain():
    """M25: el sonido unido se mide primero y se le aplica después una sola ganancia (con un limitador de picos antes,
    porque los golpes no entran): queda en -14 LUFS (±0,5) y el cuerpo sigue sonando 10 dB más fuerte que el gancho (sin
    el bombeo de la pasada única, que los acerca)."""
    import numpy as np
    from checks import measure_loudness
    from reel_contracts import TARGET_LOUDNESS_LUFS
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder, with_layout=False)
        _louder_body(paths)
        reel = os.path.join(folder, "reel_h1_v1.mp4")
        result = join_pieces([paths["hook"], paths["body"]], reel)
        loudness = measure_loudness(reel)
        decoded = subprocess.run([FFMPEG, "-v", "error", "-i", reel, "-ac", "1", "-ar", "48000", "-f", "f32le", "-"],
                                 capture_output=True, check=True).stdout
    samples = np.frombuffer(decoded, np.float32)
    margin, split = 4800, int(HOOK_FRAMES / FPS * 48000)
    difference = _tone_db(samples[split + margin:-margin]) - _tone_db(samples[margin:split - margin])
    assert abs(loudness - TARGET_LOUDNESS_LUFS) <= 0.5, loudness
    assert abs(difference - (LOUD_BODY_DB - QUIET_HOOK_DB)) <= 0.5, f"la diferencia quedó en {difference:.2f} dB"
    assert "ganancia fija" in result.loudness and "limitador" in result.loudness, result.loudness


def test_a_loudness_measurement_that_fails_is_a_join_error():
    """Codex en el PR #30: si ffmpeg no puede medir el sonido unido, la falla es un JoinError (join_pieces.py la
    informa, también con --json), no un traceback de loudness_normalization."""
    from fractions import Fraction
    from piece_join import PieceVideo, joined_loudness
    with tempfile.TemporaryDirectory() as folder:
        missing = PieceVideo(os.path.join(folder, "no_existe.mp4"), SIZE[0], SIZE[1], Fraction(FPS), HOOK_FRAMES, True)
        try:
            joined_loudness([missing, missing])
        except JoinError as error:
            message = str(error)
        else:
            raise AssertionError("tenía que fallar con JoinError")
    assert "volumen" in message and "no_existe.mp4" in message, message


def test_does_not_overwrite_a_version_without_force():
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        reel = os.path.join(folder, "reel_h1_v1.mp4")
        join_pieces([paths["hook"], paths["body"]], reel)
        before = os.path.getmtime(reel)
        try:
            join_pieces([paths["hook"], paths["body"]], reel)
            raise AssertionError("tenía que negarse a pisar el reel")
        except JoinError as error:
            assert "--force" in str(error)
        assert os.path.getmtime(reel) == before
        join_pieces([paths["hook"], paths["body"]], reel, force=True)


def test_force_does_not_keep_an_editorial_report_from_a_previous_version():
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        output = os.path.join(folder, "joined.mp4")
        report_path = os.path.join(folder, "joined.editorial.json")
        _write(report_path, {"issues": []})
        join_pieces(list(paths.values()), output, force=True)
        assert not os.path.exists(report_path), (
            "ERROR: quedó el informe de otra versión. POR QUÉ: se verificaría el video contra el plan anterior. "
            "CÓMO: incluí el informe en la publicación atómica de cutting/piece_join.py.")


def test_pieces_from_different_raws_keep_their_cuts_verifiable_one_piece_per_raw():
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder, body_source="other_raw.mp4")
        result = join_pieces([paths["hook"], paths["body"]], os.path.join(folder, "reel.mp4"))
        manifest = load_cuts_manifest(result.cuts)
        assert MANIFEST_UNVERIFIABLE_KEY not in manifest and is_multi_source_manifest(manifest), manifest
        hook, body = manifest[MANIFEST_PIECES_KEY]
        assert (hook[MANIFEST_SOURCE_KEY], body[MANIFEST_SOURCE_KEY]) == ("raw.mp4", "other_raw.mp4")
        assert body[MANIFEST_TRANSCRIPTION_KEY] == "other_raw.words.json"
        assert hook[MANIFEST_SEGMENTS_KEY] == RAW_SEGMENTS["hook"] and body[MANIFEST_SEGMENTS_KEY] == RAW_SEGMENTS["body"]
        assert abs(hook[MANIFEST_PIECE_DURATION_KEY] - HOOK_FRAMES / FPS) < 1e-6, "la pieza dura lo que su video"
        assert abs(body[MANIFEST_PIECE_DURATION_KEY] - BODY_FRAMES / FPS) < 1e-6
        # the reel's cuts: the join between the pieces and the one inside the body
        assert [round(time, 3) for time in cut_times_in_video(manifest)] == [1.2, 2.1], cut_times_in_video(manifest)
        assert result.segments == 3 and not any("crudos" in warning for warning in result.warnings), result.warnings


def test_without_layout_the_reel_has_none_and_warns():
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder, with_layout=False)
        result = join_pieces([paths["hook"], paths["body"]], os.path.join(folder, "reel.mp4"))
        assert result.layout is None and not os.path.exists(os.path.join(folder, "reel.layout.json"))
        assert any("sin layout" in warning for warning in result.warnings), result.warnings


def test_refuses_pieces_without_cuts_or_of_another_size():
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        os.remove(os.path.join(folder, "pieces", "body_v1.cuts.json"))
        try:
            join_pieces([paths["hook"], paths["body"]], os.path.join(folder, "reel.mp4"))
            raise AssertionError("tenía que pedir la lista de cortes")
        except JoinError as error:
            assert "lista de cortes" in str(error)
        other = os.path.join(folder, "pieces", "wide.mp4")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=384x216:rate={FPS}", "-f",
                        "lavfi", "-i", "sine", "-t", "1", "-pix_fmt", "yuv420p", "-shortest", other], check=True)
        try:
            join_pieces([paths["hook"], other], os.path.join(folder, "reel.mp4"))
            raise AssertionError("tenía que negarse a unir tamaños distintos")
        except JoinError as error:
            assert "mide" in str(error)
        assert not os.path.exists(os.path.join(folder, "reel.mp4"))


def test_command_json_and_usage_errors():
    with tempfile.TemporaryDirectory() as folder:
        paths = _make_project(folder)
        reel = os.path.join(folder, "reel.mp4")
        result = subprocess.run([sys.executable, PROGRAM, paths["hook"], paths["body"], "--salida", reel, "--json"],
                                capture_output=True, text=True, encoding="utf-8")
        document = json.loads(result.stdout)
        assert result.returncode == 0 and document["ok"] and document["tramos"] == 3, result.stdout + result.stderr
        missing_output = subprocess.run([sys.executable, PROGRAM, paths["hook"], paths["body"], "--json"],
                                        capture_output=True, text=True, encoding="utf-8")
        assert missing_output.returncode == 2 and json.loads(missing_output.stdout)["ok"] is False
        again = subprocess.run([sys.executable, PROGRAM, paths["hook"], paths["body"], "--salida", reel],
                               capture_output=True, text=True, encoding="utf-8")
        assert again.returncode == 2 and "--force" in again.stderr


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
