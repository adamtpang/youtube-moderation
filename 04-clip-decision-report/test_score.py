"""Tests for the clip decision report. No keys, no network: Gemini is faked and tracing is off."""

import base64
import json
import sys
from pathlib import Path

import pytest
from langsmith import tracing_context

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "03-upload-decision"))

import score as sc  # noqa: E402
from test_decide import FakeClient, answer, make_pack  # noqa: E402

LENA_NEWS = {"decision": "restrict", "age_restricted": True, "is_news": True}


@pytest.fixture(autouse=True)
def no_tracing():
    with tracing_context(enabled=False):
        yield


def outcome(status="decided", decision="restrict", age=True, **extra):
    d = {"decision": decision, "age_restricted": age, "rule_id": "NEWS-01", "findings": [{}]}
    return {"clip_id": "CLIP-007", "status": status, "decision": d, "reasons": [], **extra}


def test_same_call_and_gate_is_a_match():
    assert sc.score(outcome(), LENA_NEWS)["match"]


def test_wrong_age_gate_is_not_a_match():
    assert not sc.score(outcome(age=False), LENA_NEWS)["match"]


def test_a_clip_sent_to_a_person_is_not_a_match_even_with_the_right_call():
    s = sc.score(outcome(status="human_review"), LENA_NEWS)
    assert not s["match"] and s["gemini"] == "restrict"


def test_news_removed_by_the_filter_is_taken_down():
    s = sc.score(outcome(decision="remove", age=False), LENA_NEWS)
    assert s["news_taken_down"] and not s["match"]


def test_news_remove_held_for_a_person_is_not_taken_down():
    assert not sc.score(outcome(status="human_review", decision="remove", age=False), LENA_NEWS)["news_taken_down"]


def test_a_failed_call_scores_as_no_match():
    s = sc.score({"clip_id": "CLIP-007", "status": "human_review", "decision": None,
                  "reasons": ["Gemini call failed"]}, LENA_NEWS)
    assert s["gemini"] == "none" and not s["match"] and not s["news_taken_down"]


def test_labels_are_read_from_the_csv(tmp_path):
    p = tmp_path / "labels.csv"
    p.write_text("clip_id,is_news_report,reviewer_decision,reviewer_age_restricted\n"
                 "CLIP-007,true,restrict,true\nCLIP-008,false,allow,false\n", encoding="utf-8")
    labels = sc.load_labels(p)
    assert labels["CLIP-007"] == LENA_NEWS
    assert labels["CLIP-008"] == {"decision": "allow", "age_restricted": False, "is_news": False}


def test_the_trace_keeps_the_prompt_but_not_the_image_bytes():
    data = base64.b64encode(b"x" * 300).decode()
    kept = sc._slim_inputs({"self": object(), "model": "m", "system_instruction": "policy",
                            "input": [{"type": "text", "text": "CLIP-007_t0000s.jpg (0:00.0)"},
                                      {"type": "image", "mime_type": "image/jpeg", "data": data}]})
    assert "self" not in kept and kept["system_instruction"] == "policy"
    assert kept["input"][0]["text"].startswith("CLIP-007")
    assert kept["input"][1] == {"type": "image", "mime_type": "image/jpeg", "bytes": 300}
    assert data not in json.dumps(kept)


def test_score_clip_runs_stage_03_through_the_traced_client(tmp_path, monkeypatch):
    packs = make_pack(tmp_path)
    monkeypatch.setattr(sc.decide, "PACKS", packs)
    monkeypatch.setattr(sc.decide.decide_clip, "__defaults__", (sc.decide.MODEL, packs))
    fake = FakeClient(json.dumps(answer()))
    r = sc.score_clip("CLIP-007", LENA_NEWS, sc.TracedGemini(fake), "gemini-4-hydrogen")
    assert r["score"]["match"] and r["outcome"]["status"] == "decided"
    sent = fake.calls[0]
    assert "harm" not in json.dumps([i.get("text", "") for i in sent["input"]]).lower()   # Lena never in the prompt


def test_the_report_states_the_targets(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "HERE", tmp_path)
    scores = [sc.score(outcome(), LENA_NEWS), sc.score(outcome(decision="remove", age=False), LENA_NEWS)]
    summary = sc.write_report(scores, "test")
    text = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert summary.startswith("1 of 2 match") and "News reports taken down:** 1 (CLIP-007)" in text
    assert "does not pass yet" in text
