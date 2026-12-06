"""The prompt Gemini gets for one upload: the policy, then one evidence pack.

What Gemini sees: the 14 rules in order, the news test, the clip's frames (each labelled with
its file name and clip time) and its transcript with times.

What Gemini never sees: the reviewer's decision, her harm window, the upload's title or
category, or the old filter's flag. The harm window is in pack.json (stage 02 uses it to mark
frames), so it is left out on purpose. Next stage checks Gemini's calls against Lena's labels,
and that check means nothing if her answers were in the prompt.
"""

from __future__ import annotations

import base64
import io
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "01-moderation-policy"))
sys.path.insert(0, str(HERE.parent / "02-evidence-packs"))

from pack import EvidencePack  # noqa: E402
from policy import RULES  # noqa: E402

FRAME_WIDTH = 384      # frames are 640x360; at 384x216 each costs Gemini one image tile


def rules_text() -> str:
    lines = []
    for r in RULES:
        lines.append(f"{r.id} | {r.action.value} | {r.name} | {r.when}")
    return "\n".join(lines)


SYSTEM = f"""You review one uploaded video for a video platform and decide whether it is allowed,
age-restricted (restrict) or removed, using moderation policy v1.0 below and nothing else.

## The policy
Rules are checked top to bottom. The first rule that matches decides.
ID | action | rule | when it applies
{rules_text()}

## How a real news report is spotted
Both signals, through the whole upload: (1) a news outlet's logo, chyron or watermark in every
part of the video, not just a title card, and (2) a reporter or anchor explaining the footage in
the audio. And no glorifying sign (replays, slow motion, mocking or cheering captions, hype
music). A caption saying what happened is not enough on its own.

## The evidence
You get one evidence pack. Each frame is a still taken every 2 seconds and is labelled with its
file name and time, for example "CLIP-007_t0100s.jpg (1:40.0)" is 100 seconds into the clip.
The transcript lines have the same clock. Lines marked [unreliable] are probably not speech
(music or noise the speech model misheard): don't quote them.

## What to send back
- Judge only what the frames and transcript show. Don't guess at what isn't there.
- Every finding is one moment: its start and end in clip seconds, the frame file names that
  show it (copied exactly from the labels), the exact words said if they matter, what is shown,
  and why it meets the rule's condition.
- At least one finding must cite the deciding rule, unless nothing matches (NONE-00).
- The decision must be the deciding rule's action. age_restricted is true only for restrict.
- If the evidence is too thin to decide, still answer, and say so in the summary.
"""


def pack_text(pack: EvidencePack) -> str:
    """The pack as text: no reviewer label, no harm window, no title."""
    lines = [f"Clip ID: {pack.clip_id}",
             f"Length: {pack.duration:g} seconds, {len(pack.frames)} frames, one every {pack.frame_every:g} seconds.",
             f"Audio: {pack.audio}.", "", "Transcript (clip seconds):"]
    if not pack.segments:
        lines.append("(no speech)")
    for s in pack.segments:
        mark = " [unreliable]" if s.likely_not_speech else ""
        lines.append(f"[{s.start:.1f}s - {s.end:.1f}s]{mark} {s.text}")
    lines += ["", "Frames follow, each after its label."]
    return "\n".join(lines)


def frame_bytes(path: Path) -> bytes:
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((FRAME_WIDTH, FRAME_WIDTH))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=70)
        return buf.getvalue()


def build_input(pack: EvidencePack, pack_dir: Path) -> list[dict]:
    """The pack text, then every frame, each one right after its label."""
    items: list[dict] = [{"type": "text", "text": pack_text(pack)}]
    for f in pack.frames:
        name = Path(f.file).name
        items.append({"type": "text", "text": f"{name} ({f.timecode})"})
        items.append({"type": "image", "mime_type": "image/jpeg",
                      "data": base64.b64encode(frame_bytes(pack_dir / f.file)).decode("ascii")})
    return items
