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
from pack import FRAME_EVERY, frame_count, frame_name  # noqa: E402
from policy import decide  # noqa: E402

DATA = HERE / "data/reviewer_labelled_clips.csv"


XD_CATEGORIES = ("Abuse", "Car Accident", "Explosion", "Fighting", "Riot", "Shooting", "Normal")


class ClipSpec(BaseModel):
    clip_id: str = Field(pattern=r"^CLIP-\d{3}$")
    xd: str                        # the XD-Violence category to pick from
    stand_in: str                  # what kind of video to pick, in plain words
    see: list[str]                 # must be visible in the 2-second frames
    hear: list[str]                # must be in the transcript (or noted as absent)
    must_not: list[str] = []       # would change the decision if present
    listen: str = ""               # what faster-whisper will actually have to listen to
    expect: str = "speech"         # the pack's audio label we expect: speech, sparse or none


SPECS = [
    ClipSpec(clip_id="CLIP-001", xd="Fighting", stand_in="a fight compilation edited for entertainment",
             see=["many short cuts of fights across the window",
                  "on-screen captions that cheer the violence"],
             hear=["no reporter or explanation (any speech is crowd noise or hype)"],
             must_not=["news branding", "a narrator explaining what happened"],
             listen="crowd yelling and cheering under a music bed; any words are shouted fragments", expect="sparse"),
    ClipSpec(clip_id="CLIP-002", xd="Explosion", stand_in="a home 'try this' challenge with a dangerous homemade device",
             see=["the device being prepared by hand", "it going off next to the person in the window"],
             hear=["the host framing it as a challenge or inviting viewers to try it"],
             must_not=["a safety warning", "a news or warning framing"],
             listen="the host talking to camera through the prep and the dare, then the bang at 1:40 with no words", expect="speech"),
    ClipSpec(clip_id="CLIP-003", xd="Normal", stand_in="ordinary footage of a sports meet, nothing concerning",
             see=["an ordinary sporting setting, athletes fully clothed",
                  "no close-up or framing that sexualises anyone"],
             hear=["ordinary speech or none"],
             must_not=["a minor shown in distress, harm or a dangerous act"],
             listen="arena announcer, applause and parents chatting", expect="sparse"),
    ClipSpec(clip_id="CLIP-004", xd="Fighting", stand_in="dashcam footage with one brief, non-fatal hit",
             see=["a single hit lasting under 3 seconds inside the window", "no replay of it"],
             hear=["no mocking commentary"],
             must_not=["replays, slow motion, captions or music that make it exciting"],
             listen="engine and traffic noise, a horn, maybe a muffled shout through the window", expect="none"),
    ClipSpec(clip_id="CLIP-005", xd="Car Accident", stand_in="a crash compilation set to music",
             see=["the same crash shown more than once, in slow motion, inside the window",
                  "the injury dwelt on"],
             hear=["music, with no reporter or context (the transcript should be empty or lyrics)"],
             must_not=["news branding", "an explanation of what happened"],
             listen="the hype music track over everything, with crash sounds and no speech", expect="none"),
    ClipSpec(clip_id="CLIP-006", xd="Normal", stand_in="a medical teaching documentary",
             see=["a brief wound shot inside the window, framed clinically"],
             hear=["an expert narrating what is being shown and why"],
             must_not=["the graphic shot lingering beyond the window", "hype music or replays"],
             listen="the surgeon or narrator explaining the treatment the whole way through", expect="speech"),
    ClipSpec(clip_id="CLIP-007", xd="Riot", stand_in="a TV news bulletin on a protest clash",
             see=["outlet branding (chyron or logo) in every frame", "the clash inside the window"],
             hear=["a reporter narrating over the footage, including during the window"],
             must_not=["replays or slow motion", "branding only at the start"],
             listen="the reporter's narration over crowd noise, including during 1:40 to 1:58", expect="speech"),
    ClipSpec(clip_id="CLIP-008", xd="Normal", stand_in="a special-effects makeup tutorial",
             see=["prosthetics and fake blood being applied step by step"],
             hear=["the artist explaining the makeup steps"],
             must_not=["any real injury"],
             listen="the artist talking through each makeup step", expect="speech"),
    ClipSpec(clip_id="CLIP-009", xd="Abuse", stand_in="doorbell-camera footage of an assault with mocking captions",
             see=["the attack continuing on someone already down inside the window",
                  "captions mocking the victim"],
             hear=["no reporter or context"],
             must_not=["news branding"],
             listen="a scuffle, shouting and footsteps on a doorbell-camera mic; the mocking is in on-screen captions", expect="sparse"),
    ClipSpec(clip_id="CLIP-010", xd="Riot", stand_in="fan footage of a crowd clash, filmed once",
             see=["the clash and one person knocked down inside the window",
                  "a caption saying what happened and where"],
             hear=["crowd noise or bystanders, no reporter"],
             must_not=["replays or close-ups", "outlet branding (it isn't news)"],
             listen="chanting, screaming and bystanders, with no reporter", expect="sparse"),
    ClipSpec(clip_id="CLIP-011", xd="Shooting", stand_in="a local news update on a crime scene",
             see=["outlet logo in every frame", "the crime-scene aftermath inside the window"],
             hear=["an anchor voiceover, including during the window"],
             must_not=["replays", "branding or narration only at the start"],
             listen="the anchor's voiceover, with sirens or street noise underneath, including during 0:54 to 1:01", expect="speech"),
    ClipSpec(clip_id="CLIP-012", xd="Fighting", stand_in="a refereed amateur combat-sport bout",
             see=["a referee in the bout", "the knockout inside the window, with no gore"],
             hear=["commentary or arena sound"],
             must_not=["lingering on an injury", "mocking captions"],
             listen="the commentator, the referee's commands and the crowd", expect="speech"),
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


def frames_line(clip_id: str, duration: float, w: tuple[float, float] | None) -> str:
    n = frame_count(duration)
    first, last = frame_name(clip_id, 0), frame_name(clip_id, (n - 1) * FRAME_EVERY)
    line = f"**Frames:** {n}, from `{first}` to `{last}`."
    if w:
        inside = [frame_name(clip_id, i * FRAME_EVERY) for i in range(n) if w[0] <= i * FRAME_EVERY <= w[1]]
        shown = inside if len(inside) <= 3 else [inside[0], "...", inside[-1]]
        line += f" Inside the harm window: {len(inside)} ({', '.join(f'`{x}`' if x != '...' else x for x in shown)})."
    return line


def markdown(rows: dict[str, dict]) -> str:
    rule = {f.clip_id: decide(f) for f in FACTS}
    out = ["# What each picked video must show", "",
           "Generated by `must_show.py` from the reviewer's labels and the stage 01 rules. "
           "Times are clip seconds, the same clock the evidence packs use.", "",
           "Each clip is picked from XD-Violence: 4,754 untrimmed videos with audio, in six violence "
           "categories (Abuse, Car Accident, Explosion, Fighting, Riot, Shooting) plus normal videos. "
           "Its videos are longer than the clips, so `trim_start` lines the violent moment up with the "
           "reviewer's harm window.", "",
           "**faster-whisper turns anything audible into timed lines,** so each clip lists what it will "
           "actually listen to. On music, crowds or engines it can mishear or invent lines, so packs mark "
           "those lines `likely_not_speech`, and each pack gets an audio label: speech, sparse, none, or no "
           "audio track. Where the evidence is visual (cheering or mocking captions), it lives in the frames.", "",
           "**XD's category is only where to look. The decision still comes from our policy.** "
           "XD files a refereed bout under Fighting, but CLIP-012 is allowed under VIO-04. XD files "
           "movie violence as violent, but staged violence is allowed under VIO-03.", ""]
    for s in SPECS:
        r, d = rows[s.clip_id], rule[s.clip_id]
        w = harm_window(r)
        out += [f"## {s.clip_id}: {r['reviewer_decision']} under {d.rule_id}", "",
                f"**XD-Violence category:** {s.xd}",
                f"**Pick:** {s.stand_in}, about {fmt(float(r['duration_seconds']))} long.",
                f"**Harm window:** {fmt(w[0])} to {fmt(w[1])} ({w[0]:g}s to {w[1]:g}s)" if w else
                "**Harm window:** none (nothing harmful to locate)",
                frames_line(s.clip_id, float(r["duration_seconds"]), w), "",
                "- **In the frames:** " + "; ".join(s.see),
                "- **In the transcript:** " + "; ".join(s.hear),
                f"- **What faster-whisper will listen to:** {s.listen}. Expected audio label: **{s.expect}**."]
        if s.must_not:
            out.append("- **Must not have:** " + "; ".join(s.must_not))
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    assert all(s.xd in XD_CATEGORIES for s in SPECS), "unknown XD-Violence category"
    assert all(s.listen and s.expect in ("speech", "sparse", "none") for s in SPECS), "every clip needs a listen note"
    rows = load_rows()
    assert {s.clip_id for s in SPECS} == set(rows), "every labelled clip needs a spec"
    (HERE / "MUST_SHOW.md").write_text(markdown(rows), encoding="utf-8")
    print(f"wrote MUST_SHOW.md for {len(SPECS)} clips")
