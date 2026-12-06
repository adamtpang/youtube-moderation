"""Ask Gemini to judge one upload from its evidence pack, then check the answer.

    python decide.py CLIP-007              # one clip
    python decide.py                       # every clip with a pack
    python decide.py --model gemini-4-neon
    python decide.py --dry-run CLIP-007    # build the prompt, don't call Gemini

The key lives in .env (GEMINI_API_KEY=...), never in the code. Each result is written to
results/<clip_id>.json with a status:

  decided        Gemini's answer fits the schema and every finding checks out against the pack.
  human_review   anything else: the call failed, the answer was messy or incomplete, a finding
                 points at a frame or words that aren't there, or the news safeguard applies.
                 The reasons are listed, and a person decides.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from finding import UploadDecision
from prompt import SYSTEM, build_input
from pack import EvidencePack, load_pack  # noqa: E402  (path set up in prompt.py)
from policy import RULES  # noqa: E402

HERE = Path(__file__).resolve().parent
PACKS = HERE.parent / "02-evidence-packs" / "packs"
OUT = HERE / "results"
MODEL = "gemini-4-hydrogen"
ACTION = {r.id: r.action.value for r in RULES}
TIMEOUT = 300          # seconds; a call that hangs longer goes to a person
SLACK = 2.0            # one frame gap: a frame or word may sit this far outside a finding's moment


class Outcome(BaseModel):
    clip_id: str
    status: Literal["decided", "human_review"]
    reasons: list[str] = []           # why a person has to look, empty when decided
    decision: UploadDecision | None = None
    model: str
    raw: str = ""                     # Gemini's answer as received, kept for the reviewer


# ---------- checks ----------

def _letters(text: str) -> str:
    """Only letters and digits, lowercased. Whisper splits and punctuates words its own way
    ("y" + "’all", "courting."), so quotes are matched on the letters, not the spacing."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def quote_in_transcript(quote: str, pack: EvidencePack, start: float, end: float) -> bool:
    """The quote is real, word for word, among the trusted words, and it begins in the moment.

    It may run on past the moment. Gemini often cites one instant and quotes the whole sentence
    that starts there, and a reporter's sentence can last six seconds. What has to hold is that
    the words were really said and that they start where the finding says."""
    want = _letters(quote)
    if not want:
        return True
    said, begins = "", []                       # every trusted word's letters, and where each begins
    for w in pack.trusted_words():
        begins.append((len(said), w.start))
        said += _letters(w.text)
    at = said.find(want)
    while at != -1:
        spoken = max(t for pos, t in begins if pos <= at)       # start time of the quote's first word
        if start - SLACK <= spoken <= end + SLACK:
            return True
        at = said.find(want, at + 1)
    return False


def check(d: UploadDecision, pack: EvidencePack) -> list[str]:
    """Every reason this answer can't be trusted as it stands. Empty means it checks out."""
    problems = []
    if d.clip_id != pack.clip_id:
        problems.append(f"answer is for {d.clip_id}, the pack is {pack.clip_id}")
    if ACTION[d.rule_id] != d.decision:
        problems.append(f"{d.rule_id} is a {ACTION[d.rule_id]} rule, but the decision is {d.decision}")
    if d.age_restricted != (d.decision == "restrict"):
        problems.append(f"age_restricted is {d.age_restricted} for a {d.decision}")
    if d.rule_id != "NONE-00" and d.rule_id not in {f.rule_id for f in d.findings}:
        problems.append(f"no finding cites the deciding rule {d.rule_id}")
    frames = {Path(f.file).name: f.t for f in pack.frames}
    for i, f in enumerate(d.findings, 1):
        tag = f"finding {i} ({f.rule_id})"
        if not 0 <= f.start_s <= f.end_s <= pack.duration + 1e-6:
            problems.append(f"{tag}: {f.start_s:g}s to {f.end_s:g}s isn't inside the {pack.duration:g}s clip")
        if not f.frames:
            problems.append(f"{tag}: cites no frame")
        for name in f.frames:
            if name not in frames:
                problems.append(f"{tag}: cites {name}, which isn't in the pack")
            elif not f.start_s - SLACK <= frames[name] <= f.end_s + SLACK:
                problems.append(f"{tag}: {name} is at {frames[name]:g}s, outside {f.start_s:g}s to {f.end_s:g}s")
        if not quote_in_transcript(f.quote, pack, f.start_s, f.end_s):
            problems.append(f"{tag}: the quote \"{f.quote}\" isn't in the transcript at that time")
    # Policy v1.0's news safeguard: nothing that looks like news is removed without a person.
    if d.decision == "remove" and (d.outlet_branding_throughout or d.reporter_narration):
        problems.append("remove on an upload with a news signal: a person decides (news safeguard)")
    return problems


# ---------- calling Gemini ----------

def load_key() -> str:
    """The key in this project's .env wins over a GEMINI_API_KEY left in the shell by another project."""
    for env in (HERE / ".env", HERE.parent / ".env"):
        if env.exists():
            for line in env.read_text(encoding="utf-8-sig").splitlines():
                k, _, v = line.partition("=")
                if k.strip() == "GEMINI_API_KEY" and v.strip():
                    return v.strip().strip('"\'')
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        sys.exit("No GEMINI_API_KEY. Copy .env.example to .env in this folder and paste your key "
                 "from https://aistudio.google.com/api-keys")
    return key


def ask_gemini(client, model: str, items: list[dict]) -> str:
    interaction = client.interactions.create(
        model=model, system_instruction=SYSTEM, input=items, store=False, timeout=TIMEOUT,
        response_format={"type": "text", "mime_type": "application/json",
                         "schema": UploadDecision.model_json_schema()})
    return interaction.output_text or ""


def decide_clip(clip_id: str, client, model: str = MODEL, packs: Path = PACKS) -> Outcome:
    pack = load_pack(packs / clip_id / "pack.json")
    items = build_input(pack, packs / clip_id)
    try:
        raw = ask_gemini(client, model, items)
    except Exception as e:     # network, quota, timeout, safety block: a person decides
        return Outcome(clip_id=clip_id, status="human_review", model=model,
                       reasons=[f"Gemini call failed: {type(e).__name__}: {str(e)[:300]}"])
    if not raw.strip():
        return Outcome(clip_id=clip_id, status="human_review", model=model,
                       reasons=["Gemini sent back an empty answer"])
    try:
        d = UploadDecision.model_validate_json(raw)
    except ValidationError as e:
        return Outcome(clip_id=clip_id, status="human_review", model=model, raw=raw,
                       reasons=[f"answer doesn't fit the schema: {err['loc']} {err['msg']}" for err in e.errors()[:5]])
    problems = check(d, pack)
    return Outcome(clip_id=clip_id, status="human_review" if problems else "decided",
                   reasons=problems, decision=d, model=model, raw=raw)


def recheck(saved: dict, packs: Path = PACKS) -> Outcome:
    """Run today's checks on an answer Gemini already gave. No call: the saved reply is checked
    again, so a change to the checks shows up without spending quota. A result with no saved
    reply (a failed call), or a reply that doesn't fit the schema, comes back as it was."""
    try:
        d = UploadDecision.model_validate_json(saved.get("raw") or "")
    except ValidationError:
        return Outcome.model_validate(saved)
    problems = check(d, load_pack(packs / saved["clip_id"] / "pack.json"))
    return Outcome(clip_id=saved["clip_id"], status="human_review" if problems else "decided",
                   reasons=problems, decision=d, model=saved.get("model", ""), raw=saved["raw"])


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("clips", nargs="*")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--packs", default=str(PACKS))
    ap.add_argument("--dry-run", action="store_true", help="build the prompt only")
    ap.add_argument("--recheck", action="store_true", help="check the saved answers again, no Gemini call")
    args = ap.parse_args(argv)
    packs = Path(args.packs)
    clips = args.clips or sorted(p.name for p in packs.iterdir() if (p / "pack.json").exists())
    if args.recheck:
        for c in clips:
            path = OUT / f"{c}.json"
            before = json.loads(path.read_text(encoding="utf-8"))
            o = recheck(before, packs)
            path.write_text(o.model_dump_json(indent=1), encoding="utf-8")
            print(f"{c}: {before['status']} -> {o.status}" + "".join(f"\n    - {r}" for r in o.reasons))
        return 0
    if args.dry_run:
        for c in clips:
            pack = load_pack(packs / c / "pack.json")
            items = build_input(pack, packs / c)
            kb = sum(len(i.get("data", "")) for i in items) // 1024
            print(f"{c}: {len(pack.frames)} frames ({kb} KB of images), {len(pack.segments)} transcript lines")
        return 0
    from google import genai
    from google.genai import types
    # One attempt only. The SDK's default retries wait out a 429 (quota) for hours, so a
    # rate-limited call looked like a hang. Now it fails at once and goes to a person.
    client = genai.Client(api_key=load_key(), http_options=types.HttpOptions(
        timeout=TIMEOUT * 1000, retry_options=types.HttpRetryOptions(attempts=1)))
    OUT.mkdir(exist_ok=True)
    for c in clips:
        o = decide_clip(c, client, args.model, packs)
        (OUT / f"{c}.json").write_text(o.model_dump_json(indent=1), encoding="utf-8")
        d = o.decision
        line = f"{c}: {o.status}"
        if d:
            line += f", {d.decision} under {d.rule_id}, {len(d.findings)} finding(s)"
        print(line + "".join(f"\n    - {r}" for r in o.reasons))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
