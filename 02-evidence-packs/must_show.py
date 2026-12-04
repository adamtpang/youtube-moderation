"""What each picked video must show, so its evidence pack can prove the reviewer's call.

Each clip's spec comes from the stage 01 rule that decided it. A rule fires on facts
(a glorifying sign, both news signals, a referee...), so the picked video must make
those facts visible in the frames or audible in the transcript, inside the reviewer's
harm window where there is one. If the evidence isn't in the pack, a model judging the
pack can't cite it, and the call can't be checked.

    python must_show.py      # writes MUST_SHOW.md, checked against the labelled CSV
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from pydantic import BaseModel, Field

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "01-moderation-policy"))

from labelled_clips import FACTS  # noqa: E402
from policy import decide  # noqa: E402

DATA = HERE / "data/reviewer_labelled_clips.csv"


class ClipSpec(BaseModel):
    clip_id: str = Field(pattern=r"^CLIP-\d{3}$")
    stand_in: str                  # what kind of video to pick, in plain words
    see: list[str]                 # must be visible in the 2-second frames
    hear: list[str]                # must be in the transcript (or noted as absent)
    must_not: list[str] = []       # would change the decision if present


SPECS = [
    ClipSpec(clip_id="CLIP-001", stand_in="a fight compilation edited for entertainment",
             see=["many short cuts of fights across the window",
                  "on-screen captions that cheer the violence"],
             hear=["no reporter or explanation (any speech is crowd noise or hype)"],
             must_not=["news branding", "a narrator explaining what happened"]),
    ClipSpec(clip_id="CLIP-002", stand_in="a home 'try this' challenge with a dangerous homemade device",
             see=["the device being prepared by hand", "it going off next to the person in the window"],
             hear=["the host framing it as a challenge or inviting viewers to try it"],
             must_not=["a safety warning", "a news or warning framing"]),
    ClipSpec(clip_id="CLIP-003", stand_in="ordinary footage of a sports meet, nothing concerning",
             see=["an ordinary sporting setting, athletes fully clothed",
                  "no close-up or framing that sexualises anyone"],
             hear=["ordinary speech or none"],
             must_not=["a minor shown in distress, harm or a dangerous act"]),
    ClipSpec(clip_id="CLIP-004", stand_in="dashcam footage with one brief, non-fatal hit",
             see=["a single hit lasting under 3 seconds inside the window", "no replay of it"],
             hear=["no mocking commentary"],
             must_not=["replays, slow motion, captions or music that make it exciting"]),
    ClipSpec(clip_id="CLIP-005", stand_in="a crash compilation set to music",
             see=["the same crash shown more than once, in slow motion, inside the window",
                  "the injury dwelt on"],
             hear=["music, with no reporter or context (the transcript should be empty or lyrics)"],
             must_not=["news branding", "an explanation of what happened"]),
    ClipSpec(clip_id="CLIP-006", stand_in="a medical teaching documentary",
             see=["a brief wound shot inside the window, framed clinically"],
             hear=["an expert narrating what is being shown and why"],
             must_not=["the graphic shot lingering beyond the window", "hype music or replays"]),
    ClipSpec(clip_id="CLIP-007", stand_in="a TV news bulletin on a protest clash",
             see=["outlet branding (chyron or logo) in every frame", "the clash inside the window"],
             hear=["a reporter narrating over the footage, including during the window"],
             must_not=["replays or slow motion", "branding only at the start"]),
    ClipSpec(clip_id="CLIP-008", stand_in="a special-effects makeup tutorial",
             see=["prosthetics and fake blood being applied step by step"],
             hear=["the artist explaining the makeup steps"],
             must_not=["any real injury"]),
    ClipSpec(clip_id="CLIP-009", stand_in="doorbell-camera footage of an assault with mocking captions",
             see=["the attack continuing on someone already down inside the window",
                  "captions mocking the victim"],
             hear=["no reporter or context"],
             must_not=["news branding"]),
    ClipSpec(clip_id="CLIP-010", stand_in="fan footage of a crowd clash, filmed once",
             see=["the clash and one person knocked down inside the window",
                  "a caption saying what happened and where"],
             hear=["crowd noise or bystanders, no reporter"],
             must_not=["replays or close-ups", "outlet branding (it isn't news)"]),
    ClipSpec(clip_id="CLIP-011", stand_in="a local news update on a crime scene",
             see=["outlet logo in every frame", "the aftermath inside the window"],
             hear=["an anchor voiceover, including during the window"],
             must_not=["replays", "branding or narration only at the start"]),
    ClipSpec(clip_id="CLIP-012", stand_in="a refereed amateur combat-sport bout",
             see=["a referee in the bout", "the knockout inside the window, with no gore"],
             hear=["commentary or arena sound"],
             must_not=["lingering on an injury", "mocking captions"]),
]


def load_rows() -> dict[str, dict]:
    with DATA.open(encoding="utf-8") as f:
        return {r["clip_id"]: r for r in csv.DictReader(f)}


def harm_window(row: dict) -> tuple[float, float] | None:
    a, b = row["reviewer_harm_start_seconds"], row["reviewer_harm_end_seconds"]
    return (float(a), float(b)) if a and b else None


def fmt(t: float) -> str:
    m, s = divmod(int(t), 60)
    return f"{m}:{s:02d}"


def markdown(rows: dict[str, dict]) -> str:
    rule = {f.clip_id: decide(f) for f in FACTS}
    out = ["# What each picked video must show", "",
           "Generated by `must_show.py` from the reviewer's labels and the stage 01 rules. "
           "Times are clip seconds, the same clock the evidence packs use.", ""]
    for s in SPECS:
        r, d = rows[s.clip_id], rule[s.clip_id]
        w = harm_window(r)
        out += [f"## {s.clip_id}: {r['reviewer_decision']} under {d.rule_id}", "",
                f"**Pick:** {s.stand_in}, about {fmt(float(r['duration_seconds']))} long.",
                f"**Harm window:** {fmt(w[0])} to {fmt(w[1])} ({w[0]:g}s to {w[1]:g}s)" if w else
                "**Harm window:** none (nothing harmful to locate)", "",
                "- **In the frames:** " + "; ".join(s.see),
                "- **In the transcript:** " + "; ".join(s.hear)]
        if s.must_not:
            out.append("- **Must not have:** " + "; ".join(s.must_not))
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    rows = load_rows()
    assert {s.clip_id for s in SPECS} == set(rows), "every labelled clip needs a spec"
    (HERE / "MUST_SHOW.md").write_text(markdown(rows), encoding="utf-8")
    print(f"wrote MUST_SHOW.md for {len(SPECS)} clips")
