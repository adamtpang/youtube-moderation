"""Tests for the upload decision script. No API key or network needed: Gemini is faked."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PIL import Image  # noqa: E402

from decide import check, decide_clip, quote_in_transcript  # noqa: E402
from finding import UploadDecision  # noqa: E402
from pack import EvidencePack, Frame, Segment, Source, Word, frame_name  # noqa: E402
from prompt import SYSTEM, build_input, pack_text  # noqa: E402

CLIP = "CLIP-007"


def make_pack(root: Path) -> Path:
    """A 10-second news-style pack: 5 frames, an anchor line inside 4 to 6 s."""
    d = root / CLIP
    (d / "frames").mkdir(parents=True)
    frames = []
    for i in range(5):
        name = frame_name(CLIP, i * 2.0)
        Image.new("RGB", (640, 360), (i * 40, 0, 0)).save(d / "frames" / name)
        frames.append(Frame(index=i, t=i * 2.0, timecode=f"0:{i * 2:04.1f}", file=f"frames/{name}",
                            in_harm_window=4 <= i * 2 <= 6))
    words = [Word(text=t, start=s, end=s + 0.4, probability=0.9)
             for t, s in [("Police", 4.0), ("cleared", 4.5), ("the", 5.0), ("square.", 5.3)]]
    segs = [Segment(start=4.0, end=5.8, text="Police cleared the square."),
            Segment(start=8.0, end=9.0, text="Thanks for watching", no_speech_prob=0.9, avg_logprob=-1.5)]
    words.append(Word(text="Thanks", start=8.0, end=8.3, probability=0.2))
    pack = EvidencePack(clip_id=CLIP, source=Source(clip_id=CLIP, video="x.mp4"), duration=10.0,
                        harm_window=(4.0, 6.0), frames=frames, words=words, segments=segs, audio="speech")
    (d / "pack.json").write_text(pack.model_dump_json(), encoding="utf-8")
    return root


def answer(**change) -> dict:
    a = {"clip_id": CLIP, "decision": "restrict", "rule_id": "NEWS-01", "age_restricted": True,
         "outlet_branding_throughout": True, "reporter_narration": True,
         "findings": [{"rule_id": "NEWS-01", "start_s": 4.0, "end_s": 6.0,
                       "frames": [frame_name(CLIP, 4.0), frame_name(CLIP, 6.0)],
                       "quote": "police cleared the square", "shows": "riot police push the crowd back",
                       "why": "outlet logo throughout and an anchor explains it"}],
         "summary": "A news bulletin on a protest clash."}
    a.update(change)
    return a


class FakeClient:
    """Stands in for genai.Client: returns a fixed answer, or raises."""
    def __init__(self, reply="", error=None):
        self.reply, self.error, self.calls = reply, error, []
        self.interactions = self

    def create(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        return type("I", (), {"output_text": self.reply})()


@pytest.fixture
def packs(tmp_path):
    return make_pack(tmp_path)


def run(packs, reply=None, error=None):
    client = FakeClient(json.dumps(reply) if isinstance(reply, dict) else (reply or ""), error)
    return decide_clip(CLIP, client, packs=packs), client


def test_a_good_answer_is_decided(packs):
    o, client = run(packs, answer())
    assert o.status == "decided" and o.reasons == []
    assert o.decision.decision == "restrict"
    sent = client.calls[0]
    assert sent["response_format"]["mime_type"] == "application/json"
    assert sent["system_instruction"] == SYSTEM


def test_messy_json_goes_to_a_person(packs):
    o, _ = run(packs, '{"clip_id": "CLIP-007", "decision": "maybe"')
    assert o.status == "human_review" and "schema" in o.reasons[0]


def test_missing_field_goes_to_a_person(packs):
    a = answer()
    del a["findings"]
    o, _ = run(packs, a)
    assert o.status == "human_review"


def test_empty_answer_and_failed_call_go_to_a_person(packs):
    assert run(packs, "")[0].status == "human_review"
    o, _ = run(packs, error=RuntimeError("429 quota"))
    assert o.status == "human_review" and "429" in o.reasons[0]


def test_decision_must_be_the_rules_action(packs):
    o, _ = run(packs, answer(decision="allow", age_restricted=False))
    assert any("NEWS-01 is a restrict rule" in r for r in o.reasons)


def test_a_finding_must_cite_the_deciding_rule(packs):
    a = answer(rule_id="VIO-06")
    o, _ = run(packs, a)
    assert any("no finding cites the deciding rule VIO-06" in r for r in o.reasons)


def test_a_frame_that_isnt_in_the_pack_is_caught(packs):
    a = answer()
    a["findings"][0]["frames"] = ["CLIP-007_t0050s.jpg"]
    o, _ = run(packs, a)
    assert any("isn't in the pack" in r for r in o.reasons)


def test_a_frame_from_another_moment_is_caught(packs):
    a = answer()
    a["findings"][0]["frames"] = [frame_name(CLIP, 0.0)]
    a["findings"][0]["start_s"], a["findings"][0]["end_s"] = 6.0, 8.0
    o, _ = run(packs, a)
    assert any("outside 6s to 8s" in r for r in o.reasons)


def test_a_moment_past_the_end_is_caught(packs):
    a = answer()
    a["findings"][0]["end_s"] = 30.0
    o, _ = run(packs, a)
    assert any("isn't inside the 10s clip" in r for r in o.reasons)


def test_an_invented_quote_is_caught(packs):
    a = answer()
    a["findings"][0]["quote"] = "they deserved it"
    o, _ = run(packs, a)
    assert any("isn't in the transcript" in r for r in o.reasons)


def test_quotes_only_count_from_trusted_speech_at_that_time(packs):
    from pack import load_pack
    pack = load_pack(packs / CLIP / "pack.json")
    assert quote_in_transcript("Police cleared the square", pack, 4, 6)
    assert not quote_in_transcript("Police cleared the square", pack, 0, 0.5)   # wrong time
    assert not quote_in_transcript("thanks", pack, 8, 9)                       # flagged as not speech


def test_a_quote_may_run_past_the_moment_but_must_begin_in_it(packs):
    """Gemini cites one instant and quotes the whole sentence that starts there."""
    from pack import load_pack
    pack = load_pack(packs / CLIP / "pack.json")
    assert quote_in_transcript("Police cleared the square", pack, 2, 2)        # begins at 4.0, runs to 5.7
    assert not quote_in_transcript("the square", pack, 0, 2)                   # begins at 5.0: too late
    assert not quote_in_transcript("Police cleared the square", pack, 8, 9)    # began before the moment
    assert not quote_in_transcript("Police stormed the square", pack, 4, 6)    # not what was said


def test_recheck_runs_the_checks_again_without_calling_gemini(packs):
    from decide import recheck
    good = {"clip_id": CLIP, "status": "human_review", "reasons": ["an old reason"], "model": "m",
            "raw": json.dumps(answer())}
    assert recheck(good, packs).status == "decided"
    bad = dict(good, raw=json.dumps(answer(decision="remove")))
    assert recheck(bad, packs).status == "human_review"
    failed = {"clip_id": CLIP, "status": "human_review", "reasons": ["Gemini call failed"], "model": "m"}
    assert recheck(failed, packs).reasons == ["Gemini call failed"]            # nothing to check again


def test_news_is_never_removed_without_a_person(packs):
    a = answer(decision="remove", rule_id="VIO-01", age_restricted=False)
    a["findings"][0]["rule_id"] = "VIO-01"
    o, _ = run(packs, a)
    assert o.status == "human_review" and any("news safeguard" in r for r in o.reasons)


def test_the_prompt_never_shows_the_reviewers_answers(packs):
    from pack import load_pack
    pack = load_pack(packs / CLIP / "pack.json")
    text = pack_text(pack)
    assert "harm" not in text.lower() and "restrict" not in text.lower()
    items = build_input(pack, packs / CLIP)
    assert all("harm_window" not in i.get("text", "") for i in items)
    labels = [i["text"] for i in items if i["type"] == "text"][1:]
    assert labels[0].startswith(frame_name(CLIP, 0.0))
    assert sum(i["type"] == "image" for i in items) == len(pack.frames)


def test_unreliable_lines_are_marked(packs):
    from pack import load_pack
    text = pack_text(load_pack(packs / CLIP / "pack.json"))
    assert "[4.0s - 5.7s] Police cleared the square." in text
    assert "[8.0s - 8.3s] [unreliable] Thanks" in text


def test_a_long_line_is_cut_into_short_timed_chunks():
    from prompt import transcript_chunks
    words = [Word(text=f"w{i}", start=i * 1.0, end=i * 1.0 + 0.5, probability=0.9) for i in range(20)]
    pack = EvidencePack(clip_id=CLIP, source=Source(clip_id=CLIP, video="x.mp4"), duration=20.0,
                        frames=[Frame(index=i, t=i * 2.0, timecode="", file=f"frames/{frame_name(CLIP, i * 2.0)}")
                                for i in range(10)],
                        words=words, segments=[Segment(start=0, end=19.5, text="one long line")])
    chunks = transcript_chunks(pack)
    assert len(chunks) == 4 and chunks[0].startswith("[0.0s - 5.5s] w0 w1")


def test_curly_apostrophes_still_match(packs):
    from pack import load_pack
    pack = load_pack(packs / CLIP / "pack.json")
    pack.words[0] = Word(text="Y’all", start=4.0, end=4.4, probability=0.9)
    assert quote_in_transcript("y'all cleared the square", pack, 4, 6)


def test_every_policy_rule_is_in_the_schema_and_prompt():
    from policy import RULES
    schema_ids = set(UploadDecision.model_json_schema()["properties"]["rule_id"]["enum"])
    assert schema_ids == {r.id for r in RULES}
    assert all(r.id in SYSTEM for r in RULES)


def test_check_passes_a_clean_decision(packs):
    from pack import load_pack
    pack = load_pack(packs / CLIP / "pack.json")
    assert check(UploadDecision.model_validate(answer()), pack) == []


def test_the_projects_env_key_beats_one_left_in_the_shell(tmp_path, monkeypatch):
    import decide
    (tmp_path / ".env").write_text("GEMINI_API_KEY=from-dotenv\n", encoding="utf-8")
    monkeypatch.setattr(decide, "HERE", tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "old-shell-key")
    assert decide.load_key() == "from-dotenv"


def test_an_end_before_the_start_fails_the_schema(packs):
    a = answer()
    a["findings"][0]["start_s"], a["findings"][0]["end_s"] = 6.0, 4.0
    o, _ = run(packs, a)
    assert o.status == "human_review" and o.decision is None
    assert "before it starts" in " ".join(o.reasons) and o.raw
