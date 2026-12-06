"""Everything the upload decision page does that isn't drawing: build a pack from an uploaded
video, run the stage 03 upload decision script on it (unchanged, traced to LangSmith), and turn
the outcome into what the reviewer sees.

The page never shows a decision label unless the answer passed validation.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for stage in ("03-upload-decision", "04-clip-decision-report"):
    sys.path.insert(0, str(ROOT / stage))

import decide  # noqa: E402  (stage 03: the upload decision script, used as it is)
from langsmith import traceable  # noqa: E402
from langsmith.run_helpers import get_current_run_tree  # noqa: E402
from pack import Source, build_pack, load_pack  # noqa: E402  (stage 02, on the path via stage 03)
from policy import RULES  # noqa: E402  (stage 01)
from score import TracedGemini  # noqa: E402  (stage 04: the same LangSmith tracing)

UPLOADS = HERE / "uploads"             # uploaded videos and their packs, never committed
SAVED_PACKS = ROOT / "02-evidence-packs" / "packs"
RULE_NAMES = {r.id: r.name for r in RULES}
STATUS = {"decided": "validated", "human_review": "routed_to_human_review"}


def hhmmss(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


# ---------- what the reviewer sees ----------

def to_view(outcome: dict, pack_dir: Path | None = None, trace_url: str = "") -> dict:
    """The outcome in the sign-off criteria's words.

    `decision` is None unless the answer passed validation, so the page has nothing to print as
    a label for an upload that went to a person. Gemini's unvalidated findings are kept apart,
    as `unvalidated_findings`, for the reviewer's context only."""
    validated = outcome["status"] == "decided"
    d = outcome.get("decision") or {}
    findings = []
    for f in d.get("findings", []):
        frames = [str(pack_dir / "frames" / n) for n in f.get("frames", [])
                  if pack_dir and (pack_dir / "frames" / n).exists()]
        findings.append({
            "rule_id": f["rule_id"],
            "rule_name": RULE_NAMES.get(f["rule_id"], ""),
            "harm_start_seconds": f["start_s"],
            "harm_end_seconds": f["end_s"],
            "harm_window": f"{hhmmss(f['start_s'])} to {hhmmss(f['end_s'])}",
            "rationale": f["why"],
            "shows": f.get("shows", ""),
            "transcript_line": f.get("quote", ""),
            "frames": frames,
            "frame_names": f.get("frames", []),
        })
    return {
        "clip_id": outcome["clip_id"],
        "validation_status": STATUS[outcome["status"]],
        "decision": d.get("decision") if validated else None,
        "age_restricted": bool(validated and d.get("decision") == "restrict"),
        "rule_id": d.get("rule_id") if validated else None,
        "summary": d.get("summary", "") if validated else "",
        "findings": findings if validated else [],
        "unvalidated_findings": [] if validated else findings,
        "review_reasons": outcome.get("reasons", []),
        "langsmith_trace_url": trace_url,
        "model": outcome.get("model", ""),
    }


def missing_fields(view: dict) -> list[str]:
    """Sign-off: no finding may lack a rule ID, a harm start or a harm end. Empty means all good."""
    bad = []
    for i, f in enumerate(view["findings"], 1):
        for k in ("rule_id", "harm_start_seconds", "harm_end_seconds"):
            if f.get(k) in (None, ""):
                bad.append(f"finding {i} has no {k}")
    return bad


# ---------- building the pack and deciding ----------

def new_clip_id(root: Path = UPLOADS) -> str:
    """Uploads get IDs from CLIP-900 up, clear of the 12 labelled clips."""
    n = 900
    while (root / f"CLIP-{n}").exists():
        n += 1
    return f"CLIP-{n}"


def picture_seconds(video: Path) -> float | None:
    """How long the picture runs. An upload's sound often runs a little past its last frame, and
    stage 02 would then wait for a frame that never comes. None means: use the whole file."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=duration", "-of", "default=nw=1:nk=1", str(video)],
                             capture_output=True, text=True, check=True).stdout.strip()
        return float(out) if float(out) > 0 else None
    except (ValueError, OSError, subprocess.CalledProcessError):
        return None


def pack_from_upload(name: str, data: bytes, root: Path = UPLOADS) -> tuple[str, Path]:
    """Save the uploaded video and build its evidence pack with the stage 02 code: a frame every
    2 seconds and every spoken word with its time. No harm window, because nobody has labelled it."""
    root.mkdir(parents=True, exist_ok=True)
    clip_id = new_clip_id(root)
    (root / clip_id).mkdir()
    video = root / clip_id / ("upload" + (Path(name).suffix.lower() or ".mp4"))
    video.write_bytes(data)
    build_pack(Source(clip_id=clip_id, video=str(video), duration=picture_seconds(video)), root, None)
    return clip_id, root


def load_env() -> None:
    """Keys come from .env here, else from stage 04's .env. They win over the shell."""
    for env in (HERE / ".env", ROOT / "04-clip-decision-report" / ".env"):
        if env.exists():
            for line in env.read_text(encoding="utf-8-sig").splitlines():
                k, _, v = line.partition("=")
                if k.strip() and not k.lstrip().startswith("#") and v.strip():
                    os.environ[k.strip()] = v.strip().strip('"\'')
            return
    raise SystemExit("No .env. Copy .env.example to .env and fill in the keys.")


def gemini_client():
    from google import genai
    from google.genai import types
    return TracedGemini(genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(
        timeout=decide.TIMEOUT * 1000, retry_options=types.HttpRetryOptions(attempts=1))))


@traceable(run_type="chain", name="upload_decision_page")
def _decide(clip_id: str, packs: Path, client, model: str) -> dict:
    outcome = decide.decide_clip(clip_id, client, model, packs).model_dump()
    return {"outcome": outcome, "langsmith_trace_url": _trace_url()}


def _trace_url() -> str:
    """The LangSmith link for the run we are inside, or "" when tracing is off or unreachable."""
    try:
        run = get_current_run_tree()
        return run.get_url() if run is not None else ""
    except Exception:
        return ""


def decide_upload(clip_id: str, packs: Path, client=None, model: str | None = None) -> tuple[dict, str]:
    """Run the stage 03 script on one pack: the same Gemini call, the same Pydantic check, the same
    checks against the pack. Returns its outcome and the LangSmith trace link.

    The model is stage 03's default unless GEMINI_MODEL is set in .env, for days when that model
    is overloaded. The outcome records which model answered, and the page shows it."""
    model = model or os.environ.get("GEMINI_MODEL") or decide.MODEL
    r = _decide(clip_id, packs, client or gemini_client(), model,
                langsmith_extra={"metadata": {"clip_id": clip_id}})
    return r["outcome"], r["langsmith_trace_url"]


def saved_clips() -> list[str]:
    return sorted(p.name for p in SAVED_PACKS.iterdir() if (p / "pack.json").exists()) if SAVED_PACKS.exists() else []


__all__ = ["decide_upload", "pack_from_upload", "to_view", "missing_fields", "hhmmss", "load_env",
           "load_pack", "saved_clips", "SAVED_PACKS", "UPLOADS"]
