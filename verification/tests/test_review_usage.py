"""Check consumption using the public report and synthetic executor counts."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from director_review import check_director_review
from results import ERROR, OK
from test_director_review import _report

OPENAI = {"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 600}, "output_tokens": 100}
CLAUDE = {"input_tokens": 400, "cache_read_input_tokens": 500, "cache_creation_input_tokens": 100,
          "output_tokens": 100}
MESSAGE = ("ERROR: la revisión perdió intentos o aprobó evidencia inválida. POR QUÉ: sesga el consumo por entrega. "
           "CÓMO: revisá verification/review_usage.py y repetí test_review_usage.py.")


def attempt(identifier, provider, usage, role="editorial"):
    return dict(id=identifier, version="v1", stage="draft", role=role, provider=provider, model="demo",
                result="retry", usage=usage)


def evaluate(folder, attempts, **changes):
    video = folder / "3 Edited" / "Demo" / "v1" / "reel_v1.mp4"
    path = video.parent / "review" / "reel_v1.review.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"unit")
    report = dict(_report(video), attempts=attempts, **changes)
    path.write_text(json.dumps(report), encoding="utf-8")
    return check_director_review(video, 8)[0]


def test_retries_and_author_work_are_separate_and_cache_is_counted_once(tmp_path):
    attempts = [attempt("a", "openai", OPENAI), attempt("b", "claude", CLAUDE),
                attempt("c", "openai", OPENAI, "author")]
    result = evaluate(tmp_path, attempts)
    assert result.status == OK and "2200" in result.detail and "3300" in result.detail, MESSAGE
    partial = evaluate(tmp_path, [*attempts, attempt("d", "openai", None)])
    assert "parcial" in partial.detail and "3/4" in partial.detail, MESSAGE
    for invalid in [attempts * 2, [attempt("bad", "openai", dict(OPENAI, output_tokens=True))]]:
        assert evaluate(tmp_path, invalid).status == ERROR, MESSAGE


def test_missing_evidence_cannot_approve_a_review(tmp_path):
    assert evaluate(tmp_path, [], pending=["escucha en mono"]).status == ERROR, MESSAGE
    assert evaluate(tmp_path, [], complexity=["3d"], reviewer={"editorial": "Ana", "realization": "ana"}).status == ERROR, MESSAGE
    assert evaluate(tmp_path, [], complexity=[], reviewer={"editorial": "Ana", "realization": "Ana"}).status == OK, MESSAGE


def test_comparison_keeps_failures_and_does_not_reward_a_missed_word():
    from review_usage import cohort, improves

    failed = dict(piece="demo", attempts=[attempt("a", "openai", OPENAI)], approved=False)
    good = dict(piece="demo", attempts=[attempt("b", "claude", CLAUDE)], approved=True)
    assert cohort([failed])["per_approved"] is None, MESSAGE
    assert cohort([failed, good])["per_approved"] == 2200, MESSAGE
    assert cohort([dict(good, attempts=[attempt("b", "claude", None)])])["per_approved"] is None, MESSAGE
    trial = dict(good, expected=["hasta"], detected=["hasta"], quality=True, independent=True, cold=True)
    baseline = [dict(trial, attempts=[*trial["attempts"], attempt("c", "claude", CLAUDE)])]
    assert improves(baseline, [trial]), MESSAGE
    for change in (dict(attempts=[dict(good["attempts"][0], version="v2")]), dict(detected=[]), dict(quality=False), dict(independent=False), dict(cold=False),
                   dict(approved=False), dict(piece="otro"), dict(attempts=[attempt("d", "claude", None)])):
        assert not improves(baseline, [dict(trial, **change)]), MESSAGE
    assert not improves([trial], [trial]), MESSAGE


def test_only_reuse_checks_bound_to_the_same_inputs_and_variant(tmp_path):
    from review_usage import evidence_key
    files = [tmp_path / name for name in ("cut", "rules", "profile", "pause")]
    for path in files:
        path.write_bytes(b"initial")
    def key(variant="a"):
        return evidence_key(variant, inputs=files[:1], rules=files[1:2], configuration=files[2:3], dependencies=files[3:])
    original = key()
    assert original and key("b") != original, MESSAGE
    for path in files:
        path.write_bytes(b"changed")
        assert key() != original, MESSAGE
        path.write_bytes(b"initial")
    files[-1].unlink()
    assert key() is None, MESSAGE


def test_savings_cannot_shift_cost_drop_a_reviewer_or_swap_approvals():
    from review_usage import improves

    def trial(piece, review, author, approved):
        return dict(piece=piece, approved=approved, cold=True, quality=True, independent=True,
                    expected=["hasta"], detected=["hasta"], attempts=[
                        attempt("r", "openai", {"input_tokens": review, "output_tokens": 0}),
                        attempt("a", "openai", {"input_tokens": author, "output_tokens": 0}, "author")])

    baseline = trial("A", 1000, 100, True)
    cheaper = trial("A", 500, 100, True)
    assert improves([baseline], [cheaper]), MESSAGE
    assert not improves([baseline], [trial("A", 500, 600, True)]), MESSAGE
    assert not improves([baseline], [dict(cheaper, attempts=cheaper["attempts"][1:])]), MESSAGE
    assert not improves([baseline, dict(baseline, piece="B", approved=False)],
                        [dict(cheaper, approved=False), dict(cheaper, piece="B")]), MESSAGE


def test_processed_audio_requires_a_second_reviewer_even_when_the_tag_is_missing(tmp_path):
    from voice_origin import processed_path
    video = tmp_path / "3 Edited" / "Demo" / "v1" / "reel_v1.mp4"
    track = processed_path(video)
    track.parent.mkdir(parents=True, exist_ok=True)
    track.write_bytes(b"source")
    notes = dict(at=6, sound="Se distingue la última sílaba", mono="Se oye el cierre",
                 comparison="La voz está clara en la mezcla")
    result = evaluate(tmp_path, [], complexity=[], reviewer={"editorial": "Ana", "realization": "Ana"}, listening=notes)
    assert result.status == ERROR and "independientes" in result.detail, MESSAGE


def test_synthesis_swapped_models_false_alarms_and_duplicate_calls_are_not_savings():
    import pytest
    from review_usage import cohort, improves
    reader = attempt("r", "openai", OPENAI)
    author = dict(attempt("a", "openai", OPENAI, "author"), model="author-model")
    trial = dict(piece="demo", attempts=[reader, author], approved=True, expected=[], detected=[],
                 quality=True, independent=True, cold=True)
    cheaper = dict(reader, usage={"input_tokens": 300, "output_tokens": 50})
    candidate = dict(trial, attempts=[cheaper, author])
    assert improves([trial], [candidate]), MESSAGE
    assert not improves([trial], [dict(candidate, detected=["corte falso"])]), MESSAGE
    assert not improves([trial], [dict(candidate, attempts=[dict(cheaper, model=author["model"]),
                                                           dict(author, model=reader["model"])])]), MESSAGE
    for record in [trial, candidate]:
        record["attempts"][0]["role"] = "synthesis"
    assert not improves([trial], [candidate]), MESSAGE
    with pytest.raises(ValueError, match="repetido"):
        cohort([trial, trial])


def test_stage_loss_repeated_defects_and_unmeasured_review_are_visible():
    from review_usage import improves
    reader = attempt("r", "openai", OPENAI)
    trial = dict(piece="demo", attempts=[reader, dict(reader, id="b")], approved=True,
                 expected=["hasta", "hasta"], detected=["hasta", "hasta"], quality=True, independent=True, cold=True)
    assert not improves([trial], [dict(trial, attempts=[dict(reader, stage="final")])]), MESSAGE
    assert not improves([trial], [dict(trial, attempts=[reader], detected=["hasta"])]), MESSAGE
    report = [dict(reader, usage=None), attempt("a", "openai", OPENAI, "author")]
    from review_usage import consumption
    assert "Revisión desconocida" in consumption(report).describe(), MESSAGE


def test_unmeasured_review_or_unknown_verdict_prevents_a_rate():
    from review_usage import cohort
    author = dict(piece="a", approved=True, attempts=[attempt("a", "openai", OPENAI, "author")])
    summary = cohort([author])
    assert not summary["complete"] and summary["observed"] is None and summary["per_approved"] is None, MESSAGE
    other = dict(piece="b", attempts=[attempt("b", "openai", OPENAI)])
    summary = cohort([dict(other, approved=True, piece="c"), other])
    assert summary["observed"] == 2200 and not summary["complete"] and summary["per_approved"] is None, MESSAGE


def test_a_cold_run_cannot_hide_a_regression_with_warm_cache_or_another_model():
    from review_usage import improves

    def run(piece, tokens, cold=True, model="demo"):
        call = attempt(piece, "openai", {"input_tokens": tokens, "output_tokens": 0})
        return dict(piece=piece, approved=True, cold=cold, quality=True, independent=True,
                    expected=[], detected=[], attempts=[dict(call, model=model)])

    for group in (dict(cold=False), dict(model="otro")):
        assert not improves([run("a", 1000), run("b", 100, **group)],
                            [run("a", 100), run("b", 500, **group)]), MESSAGE


def test_budget_requires_a_completed_review_in_the_same_scope(tmp_path):
    from review_usage import cohort, improves

    for result in ("budget_exhausted", "pending"):
        stopped = dict(attempt("a", "openai", OPENAI), result=result)
        done = dict(stopped, id="b", result="complete")
        trial = dict(piece="demo", approved=True, cold=True, quality=True, independent=True,
                     expected=[], detected=[], attempts=[stopped])
        recovered = dict(trial, attempts=[stopped, done])
        assert evaluate(tmp_path, [stopped]).status == ERROR, MESSAGE
        assert evaluate(tmp_path, [stopped, done]).status == OK, MESSAGE
        for changes in ({"stage": "final"}, {"role": "realization"}, {"version": "v2"}):
            assert evaluate(tmp_path, [stopped, dict(done, **changes)]).status == ERROR, MESSAGE
        assert evaluate(tmp_path, [done, stopped]).status == ERROR, MESSAGE
        assert cohort([trial])["approved"] == 0, MESSAGE
        assert cohort([trial])["observed"] == 1100, MESSAGE
        assert cohort([recovered])["per_approved"] == 2200, MESSAGE
        assert not improves([recovered], [trial]), MESSAGE


def test_an_unknown_attempt_result_cannot_approve_or_measure_a_delivery(tmp_path):
    from review_usage import cohort

    stopped = dict(attempt("a", "openai", OPENAI), result="budget-exhausted")
    report = evaluate(tmp_path, [stopped])
    assert report.status == ERROR and "resultado del intento 1" in report.detail, MESSAGE
    with pytest.raises(ValueError, match="resultado del intento 1"):
        cohort([dict(piece="demo", approved=True, attempts=[stopped])])


def test_savings_cannot_come_from_a_rejected_piece_with_incomplete_review():
    from review_usage import cohort, improves

    def row(name, approved, tokens, status="complete"):
        call = dict(attempt(name, "openai", {"input_tokens": tokens, "output_tokens": 0}), result=status)
        return dict(piece=name, approved=approved, cold=True, quality=True, independent=True,
                    expected=[], detected=[], attempts=[call])

    accepted = row("A", True, 100)
    baseline = [accepted, row("B", False, 100)]
    assert improves(baseline, [accepted, row("B", False, 10)]), MESSAGE
    for rejected in (row("B", False, 10, "budget_exhausted"), row("B", False, 10, "pending"),
                     dict(row("B", False, 10), pending=["Falta lectura"])):
        candidate = [accepted, rejected]
        assert not improves(baseline, candidate), MESSAGE
        assert cohort(candidate)["per_approved"] is None, MESSAGE
        assert cohort(candidate)["observed"] == 110, MESSAGE
