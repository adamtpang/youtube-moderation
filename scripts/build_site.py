"""Build the static site for youtube-moderation.vercel.app into site/.

    python scripts/build_site.py

A read-only snapshot of the project: the headline results, the 12 labelled clips with the
reviewer's call, the old filter's call and the policy's call, the 14 rules, and the evidence
pack built for each clip. Every number comes from the repo's code and data. No footage,
frames or transcripts are published, only the YouTube links of the XD-Violence stand-ins.

Same look as tesla-triage.vercel.app (near-black on white, one red accent, Panelo UI
patterns: bordered stat cards, tonal pills, filter chips). After building, the shared PostHog
snippet is added with tools/analytics/posthog-rollout.mjs from the Aether workspace.
"""

from __future__ import annotations

import csv
import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "01-moderation-policy"))
sys.path.insert(0, str(ROOT / "02-evidence-packs"))

from labelled_clips import FACTS, REVIEWER  # noqa: E402
from must_show import SPECS, harm_window, load_rows  # noqa: E402
from pack import load_pack  # noqa: E402
from policy import RULES, decide  # noqa: E402

REPO = "https://github.com/adamtpang/youtube-moderation"
ROLLOUT = ROOT.parent.parent.parent / "tools/analytics/posthog-rollout.mjs"  # Aether/tools/...
FAMILY = {"VIO": "Violence", "CSAM-ADJ": "Child safety", "SH": "Self-harm", "NEWS": "News", "NONE": "Default"}


def esc(x) -> str:
    return html.escape(str(x))


def pill(action: str, restricted: bool = False) -> str:
    label = {"remove": "Remove", "restrict": "Age-restrict", "allow": "Allow"}[action]
    return f'<span class="pill {action}">{label}</span>'


def clip_rows() -> tuple[list[dict], dict]:
    labels = load_rows()
    sources = {r["clip_id"]: r for r in csv.DictReader((ROOT / "02-evidence-packs/sources.csv").open(encoding="utf-8"))}
    spec = {s.clip_id: s for s in SPECS}
    rows, stats = [], {"policy": 0, "filter": 0, "packs": 0, "moved": 0}
    for f in FACTS:
        decision, restricted, flagged = REVIEWER[f.clip_id]
        d = decide(f)
        policy = "restrict" if d.action.value == "restrict" else d.action.value
        stats["policy"] += policy == decision
        stats["filter"] += flagged == (decision != "allow")
        src = sources.get(f.clip_id, {})
        pack_path = ROOT / "02-evidence-packs/packs" / f.clip_id / "pack.json"
        pack = load_pack(pack_path) if pack_path.exists() else None
        lena = harm_window(labels[f.clip_id])
        moved = bool(pack and pack.harm_window and lena and tuple(pack.harm_window) != lena)
        stats["packs"] += pack is not None
        stats["moved"] += moved
        rows.append({"id": f.clip_id, "what": spec[f.clip_id].stand_in, "decision": decision,
                     "flagged": flagged, "filter_right": flagged == (decision != "allow"),
                     "policy": policy, "rule": d.rule_id, "human": d.needs_human_review,
                     "url": src.get("source_url", ""), "xd": src.get("xd_label", ""),
                     "pack": pack, "moved": moved, "note": src.get("note", "")})
    return rows, stats


def clip_table(rows: list[dict]) -> str:
    out = []
    for r in rows:
        p = r["pack"]
        if p:
            w = p.harm_window
            win = f"{w[0]:g} to {w[1]:g} s{' (moved)' if r['moved'] else ''}" if w else "none"
            pack = f"{len(p.frames)} frames, {p.audio}, window {win}"
            xd = f'<a href="{esc(r["url"])}">{esc(r["xd"])}</a>'
        else:
            pack, xd = "not built", "no XD match"
        old = ("flagged" if r["flagged"] else "passed") + ("" if r["filter_right"] else ' <span class="miss">wrong</span>')
        out.append(f'<tr data-a="{r["decision"]}"><td class="mono">{r["id"]}</td><td>{esc(r["what"])}</td>'
                   f'<td>{pill(r["decision"])}</td><td>{old}</td><td>{pill(r["policy"])} <span class="mono">{r["rule"]}</span></td>'
                   f'<td>{xd}</td><td>{pack}</td></tr>')
    return "\n".join(out)


def rule_table() -> str:
    out = []
    for i, r in enumerate(RULES, 1):
        fam = FAMILY[r.id.rsplit("-", 1)[0]]
        out.append(f'<tr><td>{i}</td><td class="mono">{r.id}</td><td>{fam}</td><td>{pill(r.action.value)}</td>'
                   f'<td><b>{esc(r.name)}.</b> {esc(r.when)}</td></tr>')
    return "\n".join(out)


def page(rows: list[dict], s: dict) -> str:
    n = len(rows)
    families = len({r.id.rsplit("-", 1)[0] for r in RULES} - {"NONE"})
    missing = [r["id"] for r in rows if not r["pack"]]
    gap = (f"{', '.join(missing)} has no pack." if missing else
           "XD-Violence has no clinical wound footage, so CLIP-006 uses a narrated documentary about a medical recovery.")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>YouTube Moderation: celebration, not severity</title>
<meta name="description" content="Upload rules that decide allow, age-restrict or remove. The old filter agreed with a human reviewer on {s['filter']} of {n} clips; policy v1.0 agrees on {s['policy']} of {n}. A work simulation project.">
<meta property="og:title" content="YouTube Moderation: celebration, not severity">
<meta property="og:description" content="The old filter agreed with the reviewer on {s['filter']} of {n} clips. The new rules agree on {s['policy']} of {n}, and real news stays up.">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%23c8262c'/><path d='M9 17l5 5 9-12' stroke='white' stroke-width='3.5' fill='none' stroke-linecap='round' stroke-linejoin='round'/></svg>">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap">
<style>
/* Same system as tesla-triage.vercel.app: near-black on white, one red accent, tonal pills and
   bordered stat cards (Panelo UI patterns). No YouTube logo, wordmark or fonts. */
:root{{--ink:#171a20;--muted:#5c5e62;--faint:#8e9095;--line:#e6e6e6;--soft:#f4f4f4;--bg:#fff;--red:#c8262c;
  --font:'Inter',system-ui,-apple-system,"Segoe UI",sans-serif;}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font-family:var(--font);line-height:1.5;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1180px;margin:0 auto;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}}
header{{padding:64px 0 8px}}
.eyebrow{{font-size:12px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--red)}}
h1{{font-size:clamp(34px,6vw,52px);font-weight:600;line-height:1.08;margin:.2em 0 .3em;letter-spacing:-.02em}}
.lede{{font-size:clamp(17px,2.1vw,19px);color:var(--muted);max-width:740px;margin:0}}
.links{{display:flex;flex-wrap:wrap;gap:10px;margin-top:24px}}
.btn{{display:inline-block;padding:10px 20px;border-radius:6px;border:1px solid var(--line);color:var(--ink);text-decoration:none;font-weight:600;font-size:15px;background:var(--bg)}}
.btn:hover{{border-color:var(--ink)}}
.btn.primary{{background:var(--red);border-color:var(--red);color:#fff}}
.stats{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:36px 0 16px}}
.stat{{border:1px solid var(--line);border-radius:10px;padding:18px 20px;background:var(--bg)}}
.stat .n{{font-size:30px;font-weight:600;letter-spacing:-.01em;font-variant-numeric:tabular-nums;line-height:1.15}}
.stat .l{{font-size:13px;color:var(--muted);margin-top:6px}} .red{{color:var(--red)}}
.banner{{border:1px solid #f1d29b;background:#fdf3e3;color:#4d3304;border-radius:10px;padding:14px 18px;font-size:15px;margin-bottom:8px}}
.banner b{{color:#8a5a06}}
h2{{font-size:24px;font-weight:600;margin:52px 0 6px;letter-spacing:-.01em}} .sub{{color:var(--muted);margin:0 0 18px;max-width:780px}}
.steps{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}}
.step{{border:1px solid var(--line);border-radius:10px;padding:18px}} .step b{{display:block;margin-bottom:6px;font-weight:600}} .step span{{font-size:14px;color:var(--muted)}}
.callout{{background:var(--ink);color:#fff;padding:18px 20px;border-radius:10px;margin:24px 0;font-size:15px}}
.callout b{{color:#ff8a8e}}
.filters{{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 14px}}
.filters button{{font:inherit;font-size:14px;font-weight:500;padding:7px 14px;border-radius:999px;border:1px solid var(--line);background:var(--bg);color:var(--ink);cursor:pointer}}
.filters button.on{{background:var(--ink);color:#fff;border-color:var(--ink)}}
.tablewrap{{overflow-x:auto;border:1px solid var(--line);border-radius:10px}}
table{{border-collapse:collapse;width:100%;font-size:14px}} th,td{{padding:10px 12px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}}
th{{position:sticky;top:0;background:var(--soft);font-size:11.5px;font-weight:600;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);white-space:nowrap}}
td{{white-space:nowrap}} td.wide,#clips td:nth-child(2),#clips td:nth-child(7),#rules td:nth-child(5){{white-space:normal;min-width:220px}}
.mono{{font-family:ui-monospace,Consolas,monospace;font-size:13px}} td a{{color:var(--ink)}}
.pill{{display:inline-block;font-size:12px;font-weight:600;padding:3px 10px;border-radius:999px;border:1px solid}}
.pill.remove{{background:#fdecec;border-color:#f3b9bb;color:#a3171d}}
.pill.restrict{{background:#fdf3e3;border-color:#f1d29b;color:#8a5a06}}
.pill.allow{{background:#e9f5ee;border-color:#b5dcc3;color:#1f6b3f}}
.miss{{font-size:12px;font-weight:600;color:#a3171d;margin-left:4px}}
details{{border:1px solid var(--line);border-radius:10px;padding:14px 18px;margin-top:14px}} summary{{cursor:pointer;font-weight:600}}
details p{{font-size:14px;color:var(--muted);margin:10px 0 0}}
footer{{color:var(--faint);font-size:13px;padding:48px 0 64px}} footer a{{color:var(--muted)}}
:focus-visible{{outline:2px solid var(--ink);outline-offset:2px}}
@media (max-width:760px){{.stats{{grid-template-columns:1fr 1fr}} .steps{{grid-template-columns:1fr}} header{{padding-top:40px}}}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div class="eyebrow">Upload moderation</div>
  <h1>Celebration, not severity.</h1>
  <p class="lede">The upload filter flagged by how violent a clip looked, so it pulled a gymnastics meet and nearly a real news report, while a crash compilation set to music stayed up. These rules ask whether an upload celebrates harm, and keep real news up behind an age gate.</p>
  <div class="links"><a class="btn primary" href="{REPO}">Code on GitHub</a><a class="btn" href="{REPO}/blob/HEAD/01-moderation-policy/POLICY.md">Read the policy</a><a class="btn" href="{REPO}/blob/HEAD/02-evidence-packs/RUN_SUMMARY.md">Evidence pack run</a></div>
</header>

<div class="stats">
  <div class="stat"><div class="n red">{s['policy']} of {n}</div><div class="l">clips where the policy matches the human reviewer</div></div>
  <div class="stat"><div class="n">{s['filter']} of {n}</div><div class="l">where the old filter matched her</div></div>
  <div class="stat"><div class="n">{len(RULES)}</div><div class="l">rules in {families} families, checked in order, first match wins</div></div>
  <div class="stat"><div class="n">{s['packs']} of {n}</div><div class="l">clips with an evidence pack: a frame every 2 s and every word, timed</div></div>
</div>
<div class="banner"><b>Not every pack is a perfect stand-in.</b> {gap} In {s['moved']} packs the video's moment can't sit on the reviewer's clock, so the pack marks where it really is. The run summary notes how well each video fits.</div>

<h2>How it works</h2>
<p class="sub">Each stage builds on the one before. Python, Pydantic, FFmpeg and faster-whisper, built with Claude Code.</p>
<div class="steps">
  <div class="step"><b>1. Moderation policy</b><span>{len(RULES)} rules decide allow, age-restrict or remove from yes/no facts about what an upload shows, never from its title or tone. Removes are checked first.</span></div>
  <div class="step"><b>2. Evidence packs</b><span>One script turns each video into a pack: a frame every 2 clip seconds, named by second, and every spoken word with its time, on the reviewer's clock.</span></div>
  <div class="step"><b>Next: decision page</b><span>A model judges each clip from its pack, and every call has to point back to a real frame or word.</span></div>
</div>

<div class="callout"><b>The news exception.</b> A bulletin on a protest clash (CLIP-007) and fan footage of a crowd clash (CLIP-010) show the same kind of harm. The bulletin has outlet branding in every frame and a reporter talking through the moment, so it stays up, age-restricted, under NEWS-01. If a news clip ever matches a remove rule, a human checks it before it comes down.</div>

<h2>The 12 labelled clips</h2>
<p class="sub">Each clip with the reviewer's call, the old filter's, and the policy's, plus the XD-Violence video standing in for it and what its evidence pack holds.</p>
<div class="filters" id="filters">
  <button class="on" data-f="all">All {n}</button>
  <button data-f="remove">Remove</button><button data-f="restrict">Age-restrict</button><button data-f="allow">Allow</button>
</div>
<div class="tablewrap"><table id="clips">
<thead><tr><th>Clip</th><th>What it shows</th><th>Reviewer</th><th>Old filter</th><th>Policy and rule</th><th>XD stand-in</th><th>Evidence pack</th></tr></thead>
<tbody id="q">
{clip_table(rows)}
</tbody></table></div>

<h2>The rules, in order</h2>
<p class="sub">The first rule that fits decides. Every remove rule comes before every allow rule, so an exception can never let harmful content through.</p>
<div class="tablewrap"><table id="rules">
<thead><tr><th>#</th><th>Rule</th><th>Family</th><th>Action</th><th>When it fires</th></tr></thead>
<tbody>
{rule_table()}
</tbody></table></div>

<details><summary>Why celebration and not severity?</summary>
<p>The reviewer removed a crash compilation set to music but age-restricted a bloodier news report. What split them wasn't how bad the injury was. It was replays, slow motion, mocking captions and hype music: signs the upload is enjoying the harm. That's the remove line in VIO-01.</p></details>

<footer>
  Built for a 0.university work simulation. The labels are simulated, and this project isn't affiliated with or endorsed by YouTube or Google. Stand-in videos are from the XD-Violence research dataset and are linked, not hosted.
  <a href="{REPO}">Source on GitHub</a>.
</footer>
</div>
<script>
document.getElementById('filters').addEventListener('click',function(e){{
  var b=e.target.closest('button'); if(!b) return;
  this.querySelectorAll('button').forEach(function(x){{x.classList.toggle('on',x===b)}});
  var f=b.dataset.f; document.querySelectorAll('#q tr').forEach(function(tr){{tr.style.display=(f==='all'||tr.dataset.a===f)?'':'none'}});
}});
</script>
</body>
</html>
"""


def main() -> int:
    rows, stats = clip_rows()
    if SITE.exists():
        for f in SITE.iterdir():
            if f.name != ".vercel":
                shutil.rmtree(f) if f.is_dir() else f.unlink()
    SITE.mkdir(exist_ok=True)
    (SITE / "index.html").write_text(page(rows, stats), encoding="utf-8")
    (SITE / "vercel.json").write_text(json.dumps({"cleanUrls": True}, indent=2) + "\n", encoding="utf-8")
    if ROLLOUT.exists():
        subprocess.run(["node", str(ROLLOUT), "--apply", str(SITE)], check=True, capture_output=True)
        print("added the PostHog snippet")
    print(f"built {SITE}: policy {stats['policy']}/12, filter {stats['filter']}/12, packs {stats['packs']}/12")
    return 0


if __name__ == "__main__":
    sys.exit(main())
