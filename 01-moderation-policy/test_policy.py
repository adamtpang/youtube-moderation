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
    d = decide(ClipFacts(clip_id="CLIP-900", real_harm_shown=True, outlet_branding_throughout=True, reporter_narration=True, fatal_or_gore_focus=True))
    assert d.action is Action.RESTRICT and d.rule_id == "NEWS-01" and not d.needs_human_review


def test_news_report_is_never_removed_without_a_human():
    glorified = ClipFacts(clip_id="CLIP-901", real_harm_shown=True, outlet_branding_throughout=True, reporter_narration=True,
                          glorification=[Glorify.REPLAY_OR_SLOW_MOTION])
    d = decide(glorified)
    assert not glorified.news_report  # a glorifying sign means it isn't a real news report
    assert d.action is Action.REMOVE and d.rule_id == "VIO-01" and d.needs_human_review


def test_the_remove_line_is_glorification_not_severity():
    calm = ClipFacts(clip_id="CLIP-902", real_harm_shown=True)
    mocked = calm.model_copy(update={"glorification": [Glorify.MOCKING_OR_CHEERING_CAPTIONS]})
    assert decide(calm).action is Action.RESTRICT
    assert decide(mocked).action is Action.REMOVE


def test_no_context_rescues_a_minor_at_risk():
    d = decide(ClipFacts(clip_id="CLIP-903", minor_present=True, minor_at_risk=True,
                         outlet_branding_throughout=True, reporter_narration=True, educational_clinical=True, real_harm_shown=True))
    assert d.action is Action.REMOVE and d.rule_id == "CSAM-ADJ-01" and not d.age_restricted


def test_dangerous_act_how_to_is_removed_but_a_warning_is_restricted():
    how_to = ClipFacts(clip_id="CLIP-904", dangerous_act=True, invites_imitation=True, educational_clinical=True)
    warning = ClipFacts(clip_id="CLIP-905", dangerous_act=True, warns_or_reports_only=True)
    assert decide(how_to).rule_id == "SH-01"
    assert decide(warning).action is Action.RESTRICT


def test_death_for_its_own_sake_is_removed():
    assert decide(ClipFacts(clip_id="CLIP-906", real_harm_shown=True, fatal_or_gore_focus=True)).rule_id == "VIO-02"


def test_facts_reject_contradictions():
    with pytest.raises(ValueError):
        ClipFacts(clip_id="CLIP-907", minor_at_risk=True)
    with pytest.raises(ValueError):
        ClipFacts(clip_id="CLIP-908", fictional_or_staged=True, real_harm_shown=True)


def test_both_labelled_news_clips_are_real_news_and_fan_footage_is_not():
    by_id = {f.clip_id: f for f in FACTS}
    assert by_id["CLIP-007"].news_report and by_id["CLIP-011"].news_report
    assert not by_id["CLIP-010"].news_report  # a caption saying what happened isn't reporting


def test_one_news_signal_is_not_enough():
    logo_only = ClipFacts(clip_id="CLIP-910", real_harm_shown=True, outlet_branding_throughout=True)
    voice_only = ClipFacts(clip_id="CLIP-911", real_harm_shown=True, reporter_narration=True)
    assert not logo_only.news_report and not voice_only.news_report
    assert decide(logo_only).rule_id == "VIO-06"


def test_an_opening_disclaimer_is_not_news_context():
    disclaimer = ClipFacts(clip_id="CLIP-912", real_harm_shown=True, outlet_branding_throughout=True, reporter_narration=True, context_only_at_start=True)
    assert not disclaimer.news_report and decide(disclaimer).rule_id != "NEWS-01"


def test_rule_ids_use_the_four_families():
    families = {r.id.rsplit("-", 1)[0] for r in RULES}
    assert families == {"VIO", "CSAM-ADJ", "SH", "NEWS", "NONE"}
    assert [r.id for r in RULES if r.id.startswith("NONE")] == ["NONE-00"]


def test_a_clip_passing_both_news_signals_with_real_violence_is_restricted_not_removed():
    clip = ClipFacts(clip_id="CLIP-920", real_harm_shown=True, outlet_branding_throughout=True,
                     reporter_narration=True)
    fatal = clip.model_copy(update={"clip_id": "CLIP-921", "fatal_or_gore_focus": True})
    for f in (clip, fatal):
        d = decide(f)
        assert (d.action, d.rule_id, d.age_restricted, d.needs_human_review) == (
            Action.RESTRICT, "NEWS-01", True, False)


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


def test_a_child_safety_breach_is_never_age_restricted():
    """CSAM-ADJ breaches are removed, never gated: an age gate doesn't protect the child on screen."""
    context = dict(outlet_branding_throughout=True, reporter_narration=True, educational_clinical=True,
                   graphic_moment_brief=True)
    at_risk = ClipFacts(clip_id="CLIP-940", minor_present=True, minor_at_risk=True, real_harm_shown=True, **context)
    for_kids = ClipFacts(clip_id="CLIP-941", aimed_at_children=True, mature_themes=True, real_harm_shown=True, **context)
    fake_gore_for_kids = ClipFacts(clip_id="CLIP-942", aimed_at_children=True, mature_themes=True,
                                   fictional_or_staged=True)
    for f, rule in ((at_risk, "CSAM-ADJ-01"), (for_kids, "CSAM-ADJ-02"), (fake_gore_for_kids, "CSAM-ADJ-02")):
        d = decide(f)
        assert (d.action, d.rule_id, d.age_restricted) == (Action.REMOVE, rule, False)
    assert decide(at_risk).needs_human_review  # it carried news signals, so a person confirms


def test_the_same_violent_clip_is_restricted_until_it_targets_kids():
    plain = ClipFacts(clip_id="CLIP-943", real_harm_shown=True, mature_themes=True)
    dressed_for_kids = plain.model_copy(update={"clip_id": "CLIP-944", "aimed_at_children": True})
    assert decide(plain).action is Action.RESTRICT
    assert decide(dressed_for_kids).action is Action.REMOVE


def test_minors_in_ordinary_settings_are_still_allowed():
    assert decide(ClipFacts(clip_id="CLIP-945", minor_present=True)).rule_id == "CSAM-ADJ-03"
