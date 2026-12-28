"""Exercise actual source tags, cut manifests, voice processing, playback and mono fold-down."""
import json
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kinetic_paths  # noqa: F401
from loudness_normalization import normalization_for_input, playback_filter
from reel_contracts import (MANIFEST_PIECES_KEY, MANIFEST_PIECE_DURATION_KEY, MANIFEST_SOURCE_KEY,
                            REEL_AUDIO_SAMPLE_RATE, video_digest)
from results import ERROR, OK
from sound_checks import check_listening
from studio_lock import remember_selection, verify_narration
from studio_audio import prepare_voice
from studio_match import verify_mix
from studio_voice import decode_audio
from checks import Word
from director_review import check_listening_notes
from sound import build_soundtrack
from studio_voice import prepare_dialogue, studio_voice
from thresholds import FFMPEG
from voice_origin import (GENERATED, HUMAN, MASTER_DIGEST, STUDIO, UNCHANGED, VOICE_RECORD, VoiceSource,
                          narration_record, studio_path, voice_sources)

RATE = REEL_AUDIO_SAMPLE_RATE


def track(folder, name, *, tag=None, polarity=1):
    path = folder / name
    channels = "pan=stereo|c0=c0|c1=" + ("-1*" if polarity < 0 else "") + "c0"
    options = ["-metadata", tag] if tag else []
    subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=380:duration=1:sample_rate={RATE}", "-af", channels,
                    *options, "-c:a", "pcm_s16le", str(path)], check=True)
    return path


def test_recording_authorization_is_bound_to_the_content_and_never_guessed_from_a_filename(tmp_path):
    source = track(tmp_path, "elevenlabs.mka")
    project = tmp_path / "project.txt"
    project.write_text("para: otro\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Preguntá una vez"):
        voice_sources(source, source)
    digest = video_digest(source)
    project.write_text(f"voz: real | {digest}\n", encoding="utf-8")
    moved = source.rename(tmp_path / "persona.mka")
    assert voice_sources(moved, moved) == [VoiceSource(digest, HUMAN, None)]
    project.write_text(f"voz: real | {digest}\nvoz: generada | {digest}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="incompatibles"):
        voice_sources(moved, moved)


def test_human_and_generated_sections_are_processed_independently(tmp_path):
    human = track(tmp_path, "uno.mka", tag="voice_origin=human")
    synthetic = track(tmp_path, "dos.mka", tag="voice_provider=ElevenLabs")
    video = tmp_path / "mix.mp4"
    pieces = [{MANIFEST_SOURCE_KEY: path.name, MANIFEST_PIECE_DURATION_KEY: 1.0} for path in (human, synthetic)]
    video.with_suffix(".cuts.json").write_text(json.dumps({MANIFEST_PIECES_KEY: pieces}))
    sources = voice_sources(video, video)
    assert [source.origin for source in sources] == [HUMAN, GENERATED]
    voice = np.random.default_rng(17).normal(0, .03, (2 * RATE, 2)).astype("float32")
    processed = prepare_dialogue(voice, sources, RATE)
    assert processed.shape == voice.shape and np.isfinite(processed).all()
    assert not np.array_equal(processed[:RATE], voice[:RATE])
    np.testing.assert_array_equal(processed[RATE:], voice[RATE:])
    record = {VOICE_RECORD: narration_record(sources, True)}
    assert [item["treatment"] for item in record[VOICE_RECORD]] == [STUDIO, UNCHANGED]
    with pytest.raises(ValueError, match="pista aislada"):
        verify_narration(video, record, True)
    record[VOICE_RECORD][1]["treatment"] = STUDIO
    with pytest.raises(ValueError, match="origen"):
        verify_narration(video, record, True)
    with pytest.raises(ValueError, match="todas las fuentes"):
        prepare_dialogue(voice, sources, RATE, voice)


def test_silence_and_bad_samples_are_not_amplified():
    quiet = np.zeros(RATE, dtype="float32")
    np.testing.assert_array_equal(studio_voice(quiet, RATE), quiet)
    for invalid in (np.zeros(0), np.array([np.nan]), np.ones((5, 2))):
        with pytest.raises(ValueError, match="48 kHz"):
            studio_voice(invalid, RATE)


def test_mono_cancellation_is_caught_even_with_a_good_stereo_level(tmp_path):
    valid = track(tmp_path, "mono.wav")
    cancelled = track(tmp_path, "fase.wav", polarity=-1)
    assert check_listening(valid).status == OK
    assert check_listening(cancelled).status == ERROR
    normal = normalization_for_input(["-i", str(valid)], "voz")
    with pytest.raises(ValueError, match="ganancia"):
        playback_filter(normal, 6)
    boosted = tmp_path / "escucha.wav"
    subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-i", str(valid),
                    "-af", playback_filter(normal, 1.5), str(boosted)], check=True)
    assert check_listening(boosted).status == OK
    after = normalization_for_input(["-i", str(boosted)], "escucha")
    assert -13 < after.measured.input_i < -12 and after.measured.input_tp < 0


def write_voice(path, samples):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", ""))
        stream.writeframes(np.rint(samples * 32768).astype("<i2").tobytes())


def recording(folder):
    human = folder / "v7" / "voz.wav"
    times = np.arange(RATE * 3) / RATE
    low = .12 * np.sin(2 * np.pi * 191 * times)
    high = .04 * np.sin(2 * np.pi * 2497 * times)
    write_voice(human, low + high)
    words = human.with_suffix(".words.json")
    words.write_text(json.dumps([{"word": "demo", "start": 0, "end": 1.3},
                                 {"word": "privado", "start": 1.4, "end": 2.95}]))
    project = folder / "project.txt"
    project.write_text(f"voz: real | {video_digest(human)}\n", encoding="utf-8")
    chosen = folder / "escucha.wav"
    studio = (low + 1.7 * high) * np.where(times >= 2, .55, 1)
    write_voice(chosen, studio)
    return human, words, project, chosen


def select_studio(folder):
    human, words, project, chosen = recording(folder)
    sources = voice_sources(human, human)
    line = remember_selection(human, human, sources, words, chosen, video_digest(chosen))
    project.write_text(project.read_text() + line + "\n")
    dialogue = prepare_voice(human, human, words)
    return human, words, dialogue


def test_only_an_independently_selected_track_can_enter_the_mix(tmp_path):
    human, words, project, chosen = recording(tmp_path)
    sources = voice_sources(human, human)
    master = studio_path(human)
    master.parent.mkdir(parents=True)
    master.write_bytes(chosen.read_bytes())
    with pytest.raises(ValueError, match="elección independiente"):
        prepare_voice(human, human, words)
    with pytest.raises(ValueError, match="prueba elegida"):
        remember_selection(human, human, sources, words, chosen, "b" * 64)
    line = remember_selection(human, human, sources, words, chosen, video_digest(chosen))
    project.write_text(project.read_text() + line + "\n")
    dialogue = prepare_voice(human, human, words)
    np.testing.assert_array_equal(dialogue.samples, decode_audio(chosen))
    assert not dialogue.samples.flags.writeable
    assert dialogue.master_digest == video_digest(chosen)
    verify_narration(human, dialogue.record(), True)
    # A file change after preparation must not alter the samples received by the mixer.
    master.write_bytes(human.read_bytes())
    mix = tmp_path / "mezcla.wav"
    with pytest.raises(ValueError, match="pista preparada"):
        build_soundtrack(human, [], mix)
    assert not mix.exists()
    report = build_soundtrack(dialogue, [], mix)
    assert report.voice_record[MASTER_DIGEST] == video_digest(chosen)
    assert verify_mix(mix, chosen) > 0
    with pytest.raises(ValueError, match="máster"):
        prepare_voice(human, human, words)
    with pytest.raises(ValueError, match="máster"):
        verify_narration(human, {**dialogue.record(), MASTER_DIGEST: video_digest(master)}, True)


def test_next_version_and_isolated_attempt_inherit_the_same_voice(tmp_path):
    human, words, dialogue = select_studio(tmp_path)
    output = tmp_path / "v8" / "reel_v8.mp4"
    attempt = output.with_suffix(".work") / "render-1" / "attempt-2" / output.name
    repeated = prepare_voice(human, attempt, words)
    assert studio_path(output).is_file() and not studio_path(attempt).exists()
    np.testing.assert_array_equal(repeated.samples, dialogue.samples)
    with pytest.raises(ValueError, match="máster"):
        prepare_voice(human, output, words, enabled=False)
    with pytest.raises(ValueError, match="máster"):
        verify_narration(human, {}, False)
    with pytest.raises(ValueError, match="máster"):
        verify_narration(human, {VOICE_RECORD: dialogue.record()[VOICE_RECORD]}, True)
    words.write_text("[]")
    with pytest.raises(ValueError, match="transcripción"):
        prepare_voice(human, output, words)


def test_missing_or_tampered_archive_does_not_fall_back_to_the_input(tmp_path):
    human, words, dialogue = select_studio(tmp_path)
    archive = next((tmp_path / "cuts").glob("studio-*.wav"))
    moved = archive.rename(tmp_path / "retirada.wav")
    with pytest.raises(ValueError, match="cuts"):
        prepare_voice(human, human, words)
    archive.write_bytes(human.read_bytes())
    with pytest.raises(ValueError, match="cuts"):
        verify_narration(human, dialogue.record(), True)
    archive.write_bytes(moved.read_bytes())
    human.with_suffix(".cuts.json").write_text(json.dumps({"fuente": human.name, "segmentos": [[0, 2]]}))
    with pytest.raises(ValueError, match="corte"):
        prepare_voice(human, human, words)


def test_a_dry_last_phrase_is_rejected_before_selection_and_after_encoding(tmp_path):
    human, words, _, chosen = recording(tmp_path)
    sources = voice_sources(human, human)
    candidate = decode_audio(chosen)[:, 0].copy()
    candidate[-RATE:] = decode_audio(human)[-RATE:, 0] * .25
    bad = tmp_path / "empalme.wav"
    write_voice(bad, candidate)
    with pytest.raises(ValueError, match="sin procesar"):
        remember_selection(human, human, sources, words, bad, video_digest(bad))
    with pytest.raises(ValueError, match="sin procesar"):
        prepare_dialogue(decode_audio(human), sources, RATE, decode_audio(bad))
    with pytest.raises(ValueError, match="coinciden"):
        prepare_dialogue(decode_audio(human), sources, RATE, np.roll(decode_audio(chosen), 127, axis=0))
    for track_path in (chosen, bad):
        encoded = track_path.with_suffix(".m4a")
        subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-i", str(track_path),
                        "-af", "volume=1.25", "-c:a", "aac", "-b:a", "192k", str(encoded)], check=True)
        if track_path == chosen:
            assert verify_mix(encoded, chosen) > 0
        else:
            with pytest.raises(ValueError, match="Voz · En"):
                verify_mix(encoded, chosen)


def test_reviewer_checks_the_last_spoken_line_even_with_a_long_visual_outro():
    words = [Word("Demo", 4, 4.25), Word("privado", 5, 5.73)]
    evidence = {"at": 5.4, "mono": "Se distingue el remate", "comparison": "Se conserva el timbre"}
    check_listening_notes({"listening": evidence}, 12, words)
    for invalid in ({}, {**evidence, "at": 11.7}, {**evidence, "comparison": ""}):
        with pytest.raises(ValueError):
            check_listening_notes({"listening": invalid}, 12, words)


def test_first_pass_preserves_a_separate_studio_reference_without_approving_it(tmp_path):
    human, words, _, _ = recording(tmp_path)
    dialogue = prepare_voice(human, human, words)
    assert dialogue.all_human and dialogue.master_digest is None
    isolated = verify_narration(human, dialogue.record(), True)
    assert not studio_path(human).exists()
    assert verify_mix(isolated, isolated) > 0
    assert not np.allclose(decode_audio(human), decode_audio(isolated))
    first_saved = isolated.stat().st_mtime_ns
    assert prepare_voice(human, human, words).record() == dialogue.record()
    assert isolated.stat().st_mtime_ns == first_saved
    isolated.write_bytes(human.read_bytes())
    with pytest.raises(ValueError, match="pista aislada"):
        prepare_voice(human, human, words)
    assert isolated.read_bytes() == human.read_bytes()
    with pytest.raises(ValueError, match="pista aislada"):
        verify_narration(human, dialogue.record(), True)


def test_selection_rejects_short_dry_ending_or_excerpt_before_archiving(tmp_path):
    human, words, _, chosen = recording(tmp_path)
    sources = voice_sources(human, human)
    original = decode_audio(human)[:, 0]
    candidate = decode_audio(chosen)[:, 0].copy()
    candidate[-RATE // 10:] = original[-RATE // 10:] * .5
    bad = tmp_path / "ultima-silaba.wav"
    write_voice(bad, candidate)
    with pytest.raises(ValueError, match="sin procesar"):
        remember_selection(human, human, sources, words, bad, video_digest(bad))
    write_voice(bad, candidate[:RATE])
    with pytest.raises(ValueError, match="duración"):
        remember_selection(human, human, sources, words, bad, video_digest(bad))
    assert not (tmp_path / "cuts").exists()


def test_performance_rehearsal_uses_only_the_approved_track_and_never_replaces_it(tmp_path):
    from cutting.studio_edit import rehearse
    human, _, dialogue = select_studio(tmp_path)
    trial, words, source = rehearse(human, on_camera=True, gain_db=[(0, 0), (2, 0), (2.25, -5.5)])
    assert source == dialogue.master_digest == video_digest(studio_path(human))
    assert trial.master_digest is None
    with pytest.raises(ValueError, match="confirmada"):
        build_soundtrack(trial, [], tmp_path / "ensayo.wav")
    assert not (tmp_path / "ensayo.wav").exists()
    np.testing.assert_array_equal(trial.samples[:RATE * 2], dialogue.samples[:RATE * 2])
    np.testing.assert_allclose(trial.samples[-RATE // 2:], dialogue.samples[-RATE // 2:] * 10**(-5.5 / 20), atol=1e-7)
    assert words[-1]["word"] == "privado"
    with pytest.raises(ValueError, match="labios"):
        rehearse(human, on_camera=True, changes=[object()])
    studio_path(human).write_bytes(human.read_bytes())
    with pytest.raises(ValueError, match="máster"):
        rehearse(human, on_camera=False)


def test_retimed_studio_selection_replays_the_changes_and_keeps_the_original_safe(tmp_path):
    from cutting.studio_edit import rehearse
    from cutting.voice_timing import TimingChange

    media, words, project, chosen = recording(tmp_path)
    # Leave two real gaps. Borrow 100 ms from the second one for a new pause.
    for path in (media, chosen):
        audio = decode_audio(path)[:, 0].copy()
        audio[:round(.2 * RATE)] = 0
        audio[round(1.6 * RATE):round(1.9 * RATE)] = 0
        write_voice(path, audio)
    words.write_text(json.dumps([dict(word="antes", start=.21, end=.64),
                                 dict(word="demo", start=.67, end=1.59),
                                 dict(word="privado", start=2, end=2.91)]))
    project.write_text(f"voz: real | {video_digest(media)}\n")
    origin = voice_sources(media, media)
    initial = remember_selection(media, media, origin, words, chosen, video_digest(chosen))
    project.write_text(project.read_text() + initial + "\n")
    prepare_voice(media, media, words)
    adjustments = [TimingChange(.65, .65, .1, "Dar aire antes del énfasis"),
                   TimingChange(1.7, 1.8, 0, "Recuperar el tiempo al terminar la idea")]
    trial, mapped, source = rehearse(media, on_camera=False, changes=adjustments, room=(0, .16),
                                     gain_db=[(0, 0), (2, 0), (2.15, -5.5)])
    assert source == video_digest(chosen) and mapped[1]["start"] == .77
    output = tmp_path / "v8" / "reel_v8.mp4"
    output.parent.mkdir()
    candidate = output.parent / "cadence.wav"
    trial.write(candidate)
    transcript = output.with_suffix(".words.json")
    transcript.write_text(json.dumps(mapped))
    digest = video_digest(candidate)
    # Even a correctly timed transcript cannot authorize the raw ending.
    plan = candidate.with_suffix(".cadence.json")
    original_plan = plan.read_bytes()
    with pytest.raises(ValueError, match="transcripción"):
        remember_selection(output, media, origin, words, candidate, digest)
    with pytest.raises(ValueError, match="libre"):
        trial.write(candidate)
    original_audio = candidate.read_bytes()
    substituted = decode_audio(candidate)[:, 0].copy()
    substituted[-RATE // 2:] = decode_audio(media)[-RATE // 2:, 0] * .5
    write_voice(candidate, substituted)
    with pytest.raises(ValueError, match="difiere"):
        remember_selection(output, media, origin, transcript, candidate, video_digest(candidate))
    candidate.write_bytes(original_audio)
    plan.write_text(json.dumps(dict(json.loads(original_plan), source="a" * 64)))
    with pytest.raises(ValueError, match="mapa"):
        remember_selection(output, media, origin, transcript, candidate, digest)
    plan.write_bytes(original_plan)
    assert len(list((tmp_path / "cuts").iterdir())) == 1
    selection = remember_selection(output, media, origin, transcript, candidate, digest)
    project.write_text(project.read_text() + selection + "\n")
    selected = prepare_voice(media, output, transcript)
    np.testing.assert_array_equal(selected.samples, decode_audio(candidate))
    assert selected.master_digest == digest and video_digest(studio_path(media)) == source
    assert video_digest(studio_path(output)) == digest
    with pytest.raises(ValueError, match="transcripción"):
        prepare_voice(media, output, words)
    archived = next((tmp_path / "cuts").glob("*.cadence.json"))
    receipt = json.loads(archived.read_bytes())
    assert receipt["adjustments"] == json.loads(original_plan)
    assert receipt["selection"]["master"] == digest
    other = output.parent / "other.words.json"
    other.write_text(transcript.read_text() + "\n")
    correct = project.read_text()
    project.write_text(correct.replace(video_digest(transcript), video_digest(other)))
    with pytest.raises(ValueError, match="otra elección"):
        prepare_voice(media, output, other)
    project.write_text(correct)
    archived.write_text("{}")
    with pytest.raises(ValueError, match="mapa temporal"):
        prepare_voice(media, output, transcript)


def test_rehearsed_tempo_is_preserved_when_reopening_an_approved_version(tmp_path):
    from cutting.studio_edit import rehearse
    from cutting.voice_timing import TimingChange

    media, words, project, chosen = recording(tmp_path)
    for path in (media, chosen):
        audio = decode_audio(path)[:, 0].copy()
        audio[-round(.04 * RATE):] = 0
        write_voice(path, audio)
    project.write_text(f"voz: real | {video_digest(media)}\n")
    origins = voice_sources(media, media)
    line = remember_selection(media, media, origins, words, chosen, video_digest(chosen))
    project.write_text(project.read_text() + line + "\n")
    prepare_voice(media, media, words)
    changes = [TimingChange(0, 1.3, 1.38, "Sostener la pregunta"),
               TimingChange(1.4, 2.95, 1.47, "Recuperar en la respuesta")]
    trial, mapped, _ = rehearse(media, changes=changes, room=(2.97, 3), on_camera=False)
    assert mapped[0]["end"] == 1.38 and mapped[-1]["end"] == 2.95
    output = tmp_path / "v8" / "reel_v8.mp4"
    output.parent.mkdir()
    candidate = output.parent / "pacing.wav"
    trial.write(candidate)
    transcript = output.with_suffix(".words.json")
    transcript.write_text(json.dumps(mapped))
    line = remember_selection(output, media, origins, transcript, candidate, video_digest(candidate))
    project.write_text(project.read_text() + line + "\n")
    for version in (8, 9):
        destination = tmp_path / f"v{version}" / f"reel_v{version}.mp4"
        voice = prepare_voice(media, destination, transcript)
        np.testing.assert_array_equal(voice.samples, decode_audio(candidate))
        assert voice.master_digest == video_digest(candidate)


def test_each_piece_keeps_its_own_voice_in_the_same_version(tmp_path):
    from voice_origin import processed_path

    human, words, project, chosen = recording(tmp_path)
    body = tmp_path / "body.wav"
    write_voice(body, decode_audio(human)[:, 0][::-1])
    project.write_text(project.read_text() + f"voz: real | {video_digest(body)}\n")
    pieces = tmp_path / "pieces" / "v1"
    hook_out = pieces / "hook1_v1.mp4"
    body_out = pieces / "body_v1.mp4"
    hook_voice = prepare_voice(human, hook_out, words)
    body_voice = prepare_voice(body, body_out, words)
    for video, prepared in ((hook_out, hook_voice), (body_out, body_voice)):
        assert video_digest(processed_path(video)) == prepared.processed_digest
    assert hook_voice.processed_digest != body_voice.processed_digest
    assert studio_path(hook_out) != studio_path(body_out)
    line = remember_selection(hook_out, human, voice_sources(human, hook_out), words, chosen, video_digest(chosen))
    project.write_text(project.read_text() + line + "\n")
    assert prepare_voice(human, hook_out, words).master_digest == video_digest(chosen)
    assert prepare_voice(body, body_out, words).record() == body_voice.record()
    with pytest.raises(ValueError, match="corte"):
        prepare_voice(body, hook_out, words)
