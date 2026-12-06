"""Tests for the upload decision page's logic. No keys, no network, no Streamlit: Gemini is faked."""

import json
import sys
from pathlib import Path

import pytest
from langsmith import tracing_context

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "03-upload-decision"))

import core  # noqa: E402
from test_decide import CLIP, FakeClient, answer, make_pack  # noqa: E402


@pytest.fixture(autouse=True)
def no_tracing():
    with tracing_context(enabled=False):
        yield


@pytest.fixture
def packs(tmp_path):
    return make_pack(tmp_path)


def view_for(packs, reply):
    client = core.TracedGemini(FakeClient(json.dumps(reply) if isinstance(reply, dict) else reply))
    outcome, url = core.decide_upload(CLIP, packs, client)
    return core.to_view(outcome, packs / CLIP, url)


def test_seconds_show_as_hh_mm_ss():
    assert core.hhmmss(42) == "00:00:42" and core.hhmmss(47.9) == "00:00:47"
    assert core.hhmmss(3725) == "01:02:05"


def test_a_news_restrict_shows_the_marker_and_timestamped_findings(packs):
    v = view_for(packs, answer())
    assert v["validation_status"] == "validated"
    assert v["decision"] == "restrict" and v["age_restricted"]
    f = v["findings"][0]
    assert f["rule_id"] == "NEWS-01" and f["harm_window"] == "00:00:04 to 00:00:06"
    assert f["rationale"] and f["transcript_line"] == "police cleared the square"
    assert len(f["frames"]) == 2 and all(Path(p).exists() for p in f["frames"])
    assert core.missing_fields(v) == []


def test_an_allow_or_remove_has_no_age_marker(packs):
    a = answer(decision="allow", rule_id="NONE-00", age_restricted=False,
               outlet_branding_throughout=False, reporter_narration=False, findings=[])
    v = view_for(packs, a)
    assert v["decision"] == "allow" and not v["age_restricted"] and v["findings"] == []


def test_an_answer_that_fails_the_schema_has_no_decision_label(packs):
    v = view_for(packs, '{"clip_id": "CLIP-007", "decision": "remove"')
    assert v["validation_status"] == "routed_to_human_review"
    assert v["decision"] is None and not v["age_restricted"] and v["findings"] == []
    assert v["review_reasons"]


def test_an_answer_that_fails_a_pack_check_has_no_decision_label(packs):
    a = answer()
    a["findings"][0]["frames"] = ["CLIP-007_t0050s.jpg"]
    v = view_for(packs, a)
    assert v["validation_status"] == "routed_to_human_review" and v["decision"] is None
    assert v["findings"] == [] and v["unvalidated_findings"]


def test_a_news_remove_is_never_shown_as_a_decision(packs):
    a = answer(decision="remove", rule_id="VIO-01", age_restricted=False)
    a["findings"][0]["rule_id"] = "VIO-01"
    v = view_for(packs, a)
    assert v["decision"] is None and v["validation_status"] == "routed_to_human_review"


def test_a_finding_without_a_rule_or_time_is_flagged():
    v = {"findings": [{"rule_id": "", "harm_start_seconds": 4, "harm_end_seconds": None}]}
    assert core.missing_fields(v) == ["finding 1 has no rule_id", "finding 1 has no harm_end_seconds"]


def test_the_page_calls_the_stage_03_script_unchanged(packs, monkeypatch):
    seen = []
    real = core.decide.decide_clip
    monkeypatch.setattr(core.decide, "decide_clip", lambda *a, **k: seen.append(a[0]) or real(*a, **k))
    view_for(packs, answer())
    assert seen == [CLIP]


def test_uploads_get_ids_clear_of_the_labelled_clips(tmp_path):
    assert core.new_clip_id(tmp_path) == "CLIP-900"
    (tmp_path / "CLIP-900").mkdir()
    assert core.new_clip_id(tmp_path) == "CLIP-901"


# ---------- the page itself, drawn by Streamlit's test runner ----------

def page_with(view):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(HERE / "app.py"), default_timeout=30)
    at.session_state["result"] = view
    return at.run()


def page_text(at) -> str:
    return " ".join(m.value for m in at.markdown) + " " + " ".join(h.value for h in at.subheader)


def test_the_page_shows_restrict_with_the_age_marker_and_the_window(packs):
    at = page_with(view_for(packs, answer()))
    text = page_text(at)
    assert not at.exception
    assert "RESTRICT" in text and "Age restricted" in text
    assert "00:00:04 to 00:00:06" in text and "NEWS-01" in text
    assert "`validated`" in text


def test_the_page_shows_no_decision_label_for_an_unvalidated_answer(packs):
    at = page_with(view_for(packs, '{"clip_id": "CLIP-007", "decision": "remove"'))
    text = page_text(at)
    assert not at.exception
    assert "ROUTED TO HUMAN REVIEW" in text and "`routed_to_human_review`" in text
    assert "Age restricted" not in text
    assert not any(label in text for label in ("ALLOW", "RESTRICT", "REMOVE"))
