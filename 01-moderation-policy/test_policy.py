"""Tests for moderation policy v1.0. Offline, no data files needed."""

import csv
from pathlib import Path

import pytest

from labelled_clips import FACTS, REVIEWER
from policy import RULES, Action, ClipFacts, Glorify, decide

DATA = Path(__file__).resolve().parent / "data/reviewer_labelled_clips.csv"


def test_policy_matches_all_12_reviewer_decisions():
    wrong = [(f.clip_id, decide(f).action.value, REVIEWER[f.clip_id][0])
             for f in FACTS if decide(f).action.value != REVIEWER[f.clip_id][0]]
    assert not wrong
    assert len(FACTS) == len(REVIEWER) == 12


def test_age_restriction_matches_the_reviewer():
    assert all(decide(f).age_restricted == REVIEWER[f.clip_id][1] for f in FACTS)


def test_every_rule_example_is_decided_by_that_rule():
    by_id = {f.clip_id: f for f in FACTS}
    for rule in RULES:
        for clip in rule.examples:
            assert decide(by_id[clip]).rule_id == rule.id, (rule.id, clip)


def test_old_filter_was_right_on_only_4_of_12():
    agrees = sum(flagged == (decision != "allow") for decision, _, flagged in REVIEWER.values())
    assert agrees == 4


def test_news_report_stays_up_age_restricted():
    d = decide(ClipFacts(clip_id="CLIP-900", real_harm_shown=True, news_report=True, fatal_or_gore_focus=True))
    assert d.action is Action.RESTRICT and d.rule_id == "NX-01" and not d.needs_human_review


def test_news_report_is_never_removed_without_a_human():
    glorified = ClipFacts(clip_id="CLIP-901", real_harm_shown=True, news_report=True,
                          glorification=[Glorify.REPLAY_OR_SLOW_MOTION])
    d = decide(glorified)
    assert d.action is Action.REMOVE and d.needs_human_review


def test_the_remove_line_is_glorification_not_severity():
    calm = ClipFacts(clip_id="CLIP-902", real_harm_shown=True)
    mocked = calm.model_copy(update={"glorification": [Glorify.MOCKING_OR_CHEERING_CAPTIONS]})
    assert decide(calm).action is Action.RESTRICT
    assert decide(mocked).action is Action.REMOVE


def test_no_context_rescues_a_minor_at_risk():
    d = decide(ClipFacts(clip_id="CLIP-903", minor_present=True, minor_at_risk=True,
                         news_report=True, educational_clinical=True, real_harm_shown=True))
    assert d.action is Action.REMOVE and d.rule_id == "RM-01" and not d.age_restricted


def test_dangerous_act_how_to_is_removed_but_a_warning_is_restricted():
    how_to = ClipFacts(clip_id="CLIP-904", dangerous_act=True, invites_imitation=True, educational_clinical=True)
    warning = ClipFacts(clip_id="CLIP-905", dangerous_act=True, warns_or_reports_only=True)
    assert decide(how_to).rule_id == "RM-02"
    assert decide(warning).action is Action.RESTRICT


def test_death_for_its_own_sake_is_removed():
    assert decide(ClipFacts(clip_id="CLIP-906", real_harm_shown=True, fatal_or_gore_focus=True)).rule_id == "RM-05"


def test_facts_reject_contradictions():
    with pytest.raises(ValueError):
        ClipFacts(clip_id="CLIP-907", minor_at_risk=True)
    with pytest.raises(ValueError):
        ClipFacts(clip_id="CLIP-908", fictional_or_staged=True, real_harm_shown=True)


def test_rule_ids_are_unique_and_removes_come_first():
    ids = [r.id for r in RULES]
    assert len(ids) == len(set(ids))
    actions = [r.action for r in RULES]
    last_remove = max(i for i, a in enumerate(actions) if a is Action.REMOVE)
    assert all(a is Action.REMOVE for a in actions[:last_remove + 1])


@pytest.mark.skipif(not DATA.exists(), reason="simulation data is gitignored")
def test_fixture_matches_the_labelled_csv():
    with DATA.open(encoding="utf-8") as f:
        rows = {r["clip_id"]: r for r in csv.DictReader(f)}
    for clip, (decision, restricted, flagged) in REVIEWER.items():
        r = rows[clip]
        assert r["reviewer_decision"] == decision
        assert (r["reviewer_age_restricted"] == "true") == restricted
        assert (r["current_filter_flag"] == "flagged_harmful") == flagged
        assert (r["is_news_report"] == "true") == next(f for f in FACTS if f.clip_id == clip).news_report
