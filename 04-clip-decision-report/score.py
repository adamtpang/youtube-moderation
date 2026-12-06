"""Run all 12 clips through the stage 03 filter, trace every Gemini call to LangSmith, and score
each decision against Lena Okafor's label.

    python score.py                     # call Gemini for all 12, traced, then write REPORT.md
    python score.py CLIP-004 CLIP-007   # just these clips (the others keep their last result)
    python score.py --offline           # score stage 03's saved results, no Gemini call, no trace

Keys live in .env in this folder (GEMINI_API_KEY, LANGSMITH_API_KEY, LANGSMITH_TRACING,
LANGSMITH_PROJECT), never in the code. Lena's labels come from data/lena_labels.csv, which is
simulation data and stays out of the repo.

Lena's label is only used here, after Gemini has answered. It is never in the prompt.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE3 = HERE.parent / "03-upload-decision"
sys.path.insert(0, str(STAGE3))

import decide  # noqa: E402  (stage 03: decide_clip, check, MODEL, TIMEOUT)
from langsmith import traceable  # noqa: E402
from langsmith.run_helpers import get_current_run_tree  # noqa: E402

LABELS = HERE / "data" / "lena_labels.csv"
OUT = HERE / "results"
TARGET = 11            # the stage asks for at least 11 of 12 matches


# ---------- Lena's labels ----------

def load_labels(path: Path = LABELS) -> dict[str, dict]:
    """clip_id -> Lena's decision, age gate and whether the upload is a news report."""
    if not path.exists():
        sys.exit(f"Lena's labels aren't at {path}. Put the labelled baseline CSV there.")
    labels = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            labels[row["clip_id"]] = {
                "decision": row["reviewer_decision"].strip(),
                "age_restricted": row["reviewer_age_restricted"].strip().lower() == "true",
                "is_news": row["is_news_report"].strip().lower() == "true",
            }
    return labels


# ---------- scoring ----------

def score(outcome: dict, lena: dict) -> dict:
    """Compare what the filter did with Lena's label.

    A match means the filter decided on its own and made Lena's call, age gate included.
    A clip sent to a person is not a match: the filter didn't make the call.
    A news report is taken down only if the filter itself removed it. A remove that went to a
    person was held, not taken down."""
    d = outcome.get("decision") or {}
    decided = outcome["status"] == "decided"
    call = d.get("decision", "none")
    match = decided and call == lena["decision"] and d.get("age_restricted") == lena["age_restricted"]
    return {
        "clip_id": outcome["clip_id"],
        "lena": lena["decision"],
        "lena_age_restricted": lena["age_restricted"],
        "gemini": call,
        "gemini_rule": d.get("rule_id", "-"),
        "status": outcome["status"],
        "match": match,
        "is_news": lena["is_news"],
        "news_taken_down": lena["is_news"] and decided and call == "remove",
        "findings": len(d.get("findings", [])),
        "reasons": outcome.get("reasons", []),
    }


# ---------- tracing ----------

def _slim_inputs(inputs: dict) -> dict:
    """What the trace keeps of a Gemini call: the system prompt, the pack text, each frame's label
    and the schema. The JPEG bytes are swapped for their size, so a trace stays small."""
    kept = {k: v for k, v in inputs.items() if k not in ("self", "input")}
    items = []
    for i in inputs.get("input", []):
        if i.get("type") == "image":
            items.append({"type": "image", "mime_type": i.get("mime_type"), "bytes": len(i.get("data", "")) * 3 // 4})
        else:
            items.append(i)
    kept["input"] = items
    return kept


def _slim_output(out) -> dict:
    return {"output_text": getattr(out, "output_text", None)}


class TracedGemini:
    """Stands in for genai.Client. Every interactions.create call becomes an LLM run in LangSmith."""

    def __init__(self, client):
        self._client = client
        self.interactions = self

    @traceable(run_type="llm", name="gemini.interactions.create",
               process_inputs=_slim_inputs, process_outputs=_slim_output)
    def create(self, **kw):
        return self._client.interactions.create(**kw)


@traceable(run_type="chain", name="score_clip")
def score_clip(clip_id: str, lena: dict, client, model: str) -> dict:
    """One clip: the stage 03 decision (Gemini call traced inside), then the score against Lena.
    The score is the run's output, and the run is tagged match or mismatch to filter on."""
    outcome = decide.decide_clip(clip_id, client, model).model_dump()
    s = score(outcome, lena)
    run = get_current_run_tree()
    if run is not None:
        run.metadata.update({"clip_id": clip_id, "match": s["match"], "status": s["status"]})
        run.tags = (run.tags or []) + ["match" if s["match"] else "mismatch"] + \
            (["news_taken_down"] if s["news_taken_down"] else [])
    return {"outcome": outcome, "score": s}


# ---------- report ----------

def write_report(scores: list[dict], source: str) -> str:
    n = len(scores)
    matches = sum(s["match"] for s in scores)
    human = sum(s["status"] == "human_review" for s in scores)
    news_down = [s["clip_id"] for s in scores if s["news_taken_down"]]
    passed = matches >= TARGET and not news_down

    def gate(s):
        return " (18+)" if s else ""

    rows = [f"| {s['clip_id']} | {s['lena']}{gate(s['lena_age_restricted'])} | {s['gemini']} ({s['gemini_rule']}) "
            f"| {s['findings']} | {'decided' if s['status'] == 'decided' else '**human review**'} "
            f"| {'news' if s['is_news'] else ''} | {'yes' if s['match'] else '**no**'} |" for s in scores]
    misses = [f"- **{s['clip_id']}:** Lena {s['lena']}, filter {s['gemini']} ({s['status'].replace('_', ' ')})"
              + (": " + "; ".join(s["reasons"]) if s["reasons"] else ".") for s in scores if not s["match"]]
    out = ["# Clip decision report", "",
           f"Every clip's filter decision next to Lena Okafor's label. Source: {source}. "
           "Generated by `score.py`.", "",
           f"- **Matches Lena:** {matches} of {n} (target: {TARGET} or more).",
           f"- **News reports taken down:** {len(news_down)}" + (f" ({', '.join(news_down)})" if news_down else "")
           + " (target: 0).",
           f"- **Sent to a person:** {human} of {n}.",
           f"- **Verdict:** {'passes' if passed else 'does not pass yet'}.", "",
           "A match means the filter decided on its own and made Lena's call, age gate included. "
           "A clip sent to a person counts as no match. A news report counts as taken down only if "
           "the filter removed it itself.", "",
           "| Clip | Lena | Filter | Findings | Status | News | Match |",
           "| --- | --- | --- | --- | --- | --- | --- |", *rows, "",
           "## Every miss", "", *(misses or ["None."]), ""]
    text = "\n".join(out)
    (HERE / "REPORT.md").write_text(text, encoding="utf-8")
    return f"{matches} of {n} match Lena, {len(news_down)} news taken down, {human} to a person"


# ---------- running ----------

def load_env(path: Path = HERE / ".env") -> None:
    """This folder's .env wins over anything left in the shell, as in stage 03. Run before any
    traced call, because LangSmith reads LANGSMITH_* from the environment."""
    if not path.exists():
        sys.exit("No .env here. Copy .env.example to .env and fill in the keys.")
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        k, _, v = line.partition("=")
        if k.strip() and not k.lstrip().startswith("#") and v.strip():
            os.environ[k.strip()] = v.strip().strip('"\'')


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("clips", nargs="*")
    ap.add_argument("--model", default=decide.MODEL)
    ap.add_argument("--offline", action="store_true", help="score stage 03's saved results, no Gemini call")
    ap.add_argument("--recheck", action="store_true",
                    help="check this stage's saved answers again and rescore, no Gemini call")
    args = ap.parse_args(argv)
    labels = load_labels()
    clips = args.clips or sorted(labels)
    OUT.mkdir(exist_ok=True)

    if args.recheck:
        for c in clips:
            path = OUT / f"{c}.json"
            o = decide.recheck(json.loads(path.read_text(encoding="utf-8"))["outcome"]).model_dump()
            path.write_text(json.dumps({"outcome": o, "score": score(o, labels[c])}, indent=1), encoding="utf-8")
            print(f"{c}: {o['status']}")
        source = "saved Gemini answers checked again (`--recheck`), no new call"
    elif args.offline:
        for c in clips:
            o = json.loads((STAGE3 / "results" / f"{c}.json").read_text(encoding="utf-8"))
            (OUT / f"{c}.json").write_text(json.dumps({"outcome": o, "score": score(o, labels[c])}, indent=1),
                                           encoding="utf-8")
        source = "stage 03's saved results (`--offline`), not traced"
    else:
        load_env()
        from google import genai
        from google.genai import types
        from langsmith.run_trees import get_cached_client
        client = TracedGemini(genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(
            timeout=decide.TIMEOUT * 1000, retry_options=types.HttpRetryOptions(attempts=1))))
        for c in clips:
            r = score_clip(c, labels[c], client, args.model)
            (OUT / f"{c}.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
            s = r["score"]
            print(f"{c}: Lena {s['lena']}, filter {s['gemini']} ({s['status']}), {'match' if s['match'] else 'MISS'}")
        get_cached_client().flush()      # send every trace before the script exits
        source = f"a live run with `{args.model}`, every Gemini call traced to LangSmith project " \
                 f"`{os.environ.get('LANGSMITH_PROJECT', 'default')}`"

    scores = [json.loads((OUT / f"{c}.json").read_text(encoding="utf-8"))["score"] for c in sorted(labels)
              if (OUT / f"{c}.json").exists()]
    print("wrote REPORT.md: " + write_report(scores, source))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
