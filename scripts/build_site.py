"""Build the static site for youtube-moderation.vercel.app into site/.

    python scripts/build_site.py

A read-only snapshot of the project: the headline results, the 12 labelled clips with the
reviewer's call, the old filter's call and the policy's call, the 14 rules, and the evidence
pack built for each clip. Every number comes from the repo's code and data. No footage,
frames or transcripts are published, only the YouTube links of the XD-Violence stand-ins.

Laid out like a creator studio dashboard (app bar, left navigation, dashboard cards, a content
table with tabs), so it reads as a moderation tool. It uses no YouTube logo or wordmark. After building, the shared PostHog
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


ICON = {
    "remove": '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="#cc0000" stroke-width="2"/><path d="M6 6l12 12" stroke="#cc0000" stroke-width="2"/></svg>',
    "restrict": '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><rect x="3" y="6" width="18" height="12" rx="3" fill="none" stroke="#b06000" stroke-width="2"/><text x="12" y="15.5" text-anchor="middle" font-size="8" font-weight="700" fill="#b06000" font-family="Roboto,Arial">18+</text></svg>',
    "allow": '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="#2ba640" stroke-width="2"/><path d="M8 12.5l3 3 5-6" fill="none" stroke="#2ba640" stroke-width="2"/></svg>',
}
STATUS = {"remove": "Removed", "restrict": "Age-restricted", "allow": "Allowed"}


def status(action: str) -> str:
    return f'<span class="status {action}">{ICON[action]}{STATUS[action]}</span>'


def nav_icon(d: str) -> str:
    return f'<svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="{d}" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/></svg>'


def clock(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d}"


def clip_table(rows: list[dict]) -> str:
    out = []
    for r in rows:
        p = r["pack"]
        if p:
            w = p.harm_window
            win = f"{clock(w[0])} to {clock(w[1])}{' (moved)' if r['moved'] else ''}" if w else "none"
            pack = f'<b>{len(p.frames)}</b> frames<span class="sub2">audio: {p.audio} · window: {win}</span>'
            xd = f'<a href="{esc(r["url"])}">XD-Violence stand-in: {esc(r["xd"])}</a>'
            length = clock(p.duration)
        else:
            pack, xd, length = "not built", "no XD-Violence match", ""
        old = ("Flagged" if r["flagged"] else "Passed") + ("" if r["filter_right"] else '<span class="sub2 wrong">disagreed with reviewer</span>')
        out.append(
            f'<tr data-a="{r["decision"]}"><td><div class="vid"><div class="thumb"><span>{r["id"][-3:]}</span>'
            f'<i>{length}</i></div><div><div class="vt">{esc(r["what"][0].upper() + r["what"][1:])}</div>'
            f'<div class="sub2"><span class="mono">{r["id"]}</span> · {xd}</div></div></div></td>'
            f'<td>{status(r["decision"])}</td><td>{old}</td>'
            f'<td>{status(r["policy"])}<span class="sub2 mono">{r["rule"]}</span></td><td>{pack}</td></tr>')
    return "\n".join(out)


def rule_table() -> str:
    out = []
    for i, r in enumerate(RULES, 1):
        fam = FAMILY[r.id.rsplit("-", 1)[0]]
        out.append(f'<tr><td class="num">{i}</td><td><div class="vt">{esc(r.name)}</div>'
                   f'<div class="sub2">{esc(r.when)}</div></td><td class="mono">{r.id}</td><td>{fam}</td>'
                   f'<td>{status(r.action.value)}</td></tr>')
    return "\n".join(out)


def page(rows: list[dict], s: dict) -> str:
    n = len(rows)
    fam_counts: dict[str, int] = {}
    for r in RULES:
        key = FAMILY[r.id.rsplit("-", 1)[0]]
        fam_counts[key] = fam_counts.get(key, 0) + 1
    families = len(fam_counts) - 1
    fam_rows = "".join(f'<div class="kv"><span>{k}</span><b>{v}</b></div>' for k, v in fam_counts.items() if k != "Default")
    packs = [r["pack"] for r in rows if r["pack"]]
    frames, words = sum(len(p.frames) for p in packs), sum(len(p.words) for p in packs)
    missing = [r["id"] for r in rows if not r["pack"]]
    gap = (f"{', '.join(missing)} has no pack." if missing else
           "XD-Violence has no clinical wound footage, so CLIP-006 uses a narrated documentary about a medical recovery.")
    count = {a: sum(r["decision"] == a for r in rows) for a in ("remove", "restrict", "allow")}
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Moderation Studio: celebration, not severity</title>
<meta name="description" content="Upload rules that decide allow, age-restrict or remove. The old filter agreed with a human reviewer on {s['filter']} of {n} clips; policy v1.0 agrees on {s['policy']} of {n}. A work simulation project.">
<meta property="og:title" content="Moderation Studio: celebration, not severity">
<meta property="og:description" content="The old filter agreed with the reviewer on {s['filter']} of {n} clips. The new rules agree on {s['policy']} of {n}, and real news stays up.">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='8' fill='%23ff0033'/><path d='M16 6l8 3v6c0 5-3.4 9-8 11-4.6-2-8-6-8-11V9z' fill='white'/><path d='M12.5 16l2.5 2.5 4.5-5' stroke='%23ff0033' stroke-width='2.2' fill='none' stroke-linecap='round' stroke-linejoin='round'/></svg>">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&family=Roboto+Mono:wght@400;500&display=swap">
<style>
/* Laid out like a creator studio dashboard: app bar, left navigation, dashboard cards, a content
   table with tabs. Roboto, near-black on white, blue actions, red used once. No YouTube logo,
   wordmark or play-button mark; this is a simulation project and says so in the footer. */
:root{{--ink:#0f0f0f;--muted:#606060;--line:#e5e5e5;--hover:#f2f2f2;--bg:#f9f9f9;--card:#fff;--blue:#065fd4;--red:#ff0033;
  --font:Roboto,Arial,sans-serif;--mono:'Roboto Mono',ui-monospace,Consolas,monospace}}
*{{box-sizing:border-box}} html{{scroll-behavior:smooth;scroll-padding-top:72px}}
body{{margin:0;background:var(--bg);color:var(--ink);font-family:var(--font);font-size:14px;line-height:1.45;-webkit-font-smoothing:antialiased}}
a{{color:var(--blue);text-decoration:none}} a:hover{{text-decoration:underline}}
.bar{{position:fixed;inset:0 0 auto 0;height:56px;background:var(--card);border-bottom:1px solid var(--line);display:flex;align-items:center;gap:16px;padding:0 16px;z-index:5}}
.brand{{display:flex;align-items:center;gap:10px;font-size:20px;font-weight:500;letter-spacing:-.01em;color:var(--ink);white-space:nowrap}}
.brand svg{{flex:none}}
.search{{flex:1;max-width:560px;margin:0 auto;position:relative}}
.search input{{width:100%;height:40px;border:1px solid var(--line);border-radius:999px;padding:0 16px 0 44px;font:inherit;font-size:15px;background:var(--card);color:var(--ink)}}
.search input:focus{{outline:none;border-color:var(--blue);box-shadow:inset 0 0 0 1px var(--blue)}}
.search svg{{position:absolute;left:14px;top:9px;color:var(--muted)}}
.create{{display:inline-flex;align-items:center;gap:6px;height:36px;padding:0 16px;border-radius:18px;background:var(--hover);color:var(--ink);font-weight:500;white-space:nowrap}}
.create:hover{{background:#e5e5e5;text-decoration:none}}
nav.side{{position:fixed;top:56px;bottom:0;left:0;width:240px;background:var(--card);border-right:1px solid var(--line);padding:20px 0;overflow:auto}}
.who{{text-align:center;padding:0 16px 18px}} .avatar{{width:88px;height:88px;border-radius:50%;background:var(--ink);color:#fff;display:grid;place-items:center;margin:0 auto 12px;font-size:22px;font-weight:500}}
.who b{{display:block;font-weight:500}} .who span{{color:var(--muted);font-size:12px}}
nav.side a{{display:flex;align-items:center;gap:20px;height:44px;padding:0 24px;color:var(--ink);font-weight:500}}
nav.side a:hover{{background:var(--hover);text-decoration:none}} nav.side a.on{{background:var(--hover);box-shadow:inset 4px 0 0 var(--red)}}
nav.side a svg{{color:var(--muted)}} nav.side a.on svg{{color:var(--red)}}
main{{margin:56px 0 0 240px;padding:24px 32px 64px;max-width:1500px}}
h1{{font-size:25px;font-weight:500;margin:0 0 4px;letter-spacing:-.01em}} .lede{{color:var(--muted);max-width:820px;margin:0 0 24px;font-size:15px}}
h2{{font-size:20px;font-weight:500;margin:40px 0 4px}} .sub{{color:var(--muted);margin:0 0 16px;max-width:820px}}
.cards{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;align-items:start}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:24px}}
.card h3{{font-size:18px;font-weight:500;margin:0 0 4px}} .card .cap{{color:var(--muted);font-size:13px;margin:0 0 14px}}
.big{{font-size:36px;font-weight:400;letter-spacing:-.01em;line-height:1.1;font-variant-numeric:tabular-nums}}
.meter{{height:4px;border-radius:2px;background:var(--line);margin:8px 0 14px;overflow:hidden}} .meter i{{display:block;height:100%;background:var(--blue)}} .meter.old i{{background:#909090}}
.kv{{display:flex;justify-content:space-between;padding:9px 0;border-top:1px solid var(--line);font-size:13px}} .kv span{{color:var(--muted)}} .kv b{{font-weight:500}}
.card .go{{display:inline-block;margin-top:14px;font-weight:500;text-transform:uppercase;letter-spacing:.01em}}
.notice{{display:flex;gap:14px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 20px;margin-top:24px;color:var(--muted)}}
.notice b{{color:var(--ink);font-weight:500}} .notice svg{{flex:none;color:var(--muted)}}
.tabs{{display:flex;gap:28px;border-bottom:1px solid var(--line);margin:0 0 0;overflow-x:auto}}
.tabs button{{font:inherit;font-size:15px;font-weight:500;color:var(--muted);background:none;border:0;border-bottom:3px solid transparent;padding:12px 0;cursor:pointer;white-space:nowrap}}
.tabs button.on{{color:var(--ink);border-bottom-color:var(--ink)}}
.sheet{{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}} .sheet .tabs{{padding:0 20px}}
.scroll{{overflow-x:auto}}
table{{border-collapse:collapse;width:100%}} th,td{{padding:12px 20px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}}
tr:last-child td{{border-bottom:0}} tbody tr:hover{{background:#fafafa}}
th{{font-size:12px;font-weight:500;color:var(--muted);white-space:nowrap}}
td{{font-size:13px}} td.num{{color:var(--muted);width:40px}}
.vid{{display:flex;gap:14px;min-width:360px}} .thumb{{flex:none;width:120px;height:68px;border-radius:8px;background:linear-gradient(135deg,#3d3d3d,#0f0f0f);position:relative;display:grid;place-items:center;color:#fff}}
.thumb span{{font-family:var(--mono);font-size:18px;font-weight:500;opacity:.9}} .thumb i{{position:absolute;right:4px;bottom:4px;font-style:normal;font-size:11px;font-weight:500;background:rgba(0,0,0,.8);border-radius:4px;padding:1px 4px}}
.vt{{font-size:13.500px;font-weight:500;color:var(--ink)}} .sub2{{display:block;color:var(--muted);font-size:12px;margin-top:2px}} .sub2.wrong{{color:#cc0000}}
.status{{display:inline-flex;align-items:center;gap:8px;white-space:nowrap}} .mono{{font-family:var(--mono);font-size:12px}}
#rules td:nth-child(2){{min-width:300px}} #clips td:nth-child(5){{min-width:190px}}
.empty{{padding:28px;text-align:center;color:var(--muted);display:none}}
footer{{color:var(--muted);font-size:12px;margin-top:40px;max-width:820px}}
:focus-visible{{outline:2px solid var(--blue);outline-offset:2px}}
@media (max-width:1100px){{.cards{{grid-template-columns:1fr 1fr}}}}
@media (max-width:820px){{nav.side{{position:static;width:auto;border-right:0;border-bottom:1px solid var(--line);padding:0;margin-top:56px;display:flex;overflow-x:auto}}
  .who{{display:none}} nav.side a{{height:48px;padding:0 16px;gap:8px;white-space:nowrap}} nav.side a.on{{box-shadow:inset 0 -3px 0 var(--red)}}
  main{{margin:0;padding:20px 16px 48px}} .cards{{grid-template-columns:1fr}} .create span{{display:none}} .brand{{font-size:18px}} .vid{{min-width:280px}} .thumb{{width:96px;height:54px}}}}
@media (max-width:520px){{.search{{display:none}} .bar{{justify-content:space-between}}}}
</style>
</head>
<body>
<div class="bar">
  <a class="brand" href="#top"><svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#ff0033"/><path d="M16 6l8 3v6c0 5-3.4 9-8 11-4.6-2-8-6-8-11V9z" fill="#fff"/><path d="M12.5 16l2.5 2.5 4.5-5" stroke="#ff0033" stroke-width="2.2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>Moderation Studio</a>
  <label class="search"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M16 16l5 5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg><input id="find" type="search" placeholder="Search across {n} clips" aria-label="Search clips"></label>
  <a class="create" href="{REPO}"><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M9 7l-5 5 5 5M15 7l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Source</span></a>
</div>
<nav class="side" aria-label="Sections">
  <div class="who"><div class="avatar">v1.0</div><b>Moderation policy</b><span>Upload decisions</span></div>
  <a class="on" href="#top">{nav_icon("M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z")}Dashboard</a>
  <a href="#content">{nav_icon("M4 6h16v12H4zM10 9.500v5l4.5-2.500z")}Content</a>
  <a href="#rulebook">{nav_icon("M6 4h12v16H6zM9 8h6M9 12h6M9 16h4")}Rules</a>
  <a href="{REPO}/blob/HEAD/02-evidence-packs/RUN_SUMMARY.md">{nav_icon("M4 5h16v14H4zM4 15l5-4 4 3 3-2 4 3")}Evidence packs</a>
  <a href="{REPO}/blob/HEAD/01-moderation-policy/POLICY.md">{nav_icon("M12 3l8 3v6c0 5-3.4 8-8 9-4.6-1-8-4-8-9V6z")}Policy</a>
</nav>
<main id="top">
  <h1>Moderation dashboard</h1>
  <p class="lede">The upload filter flagged by how violent a clip looked, so it pulled a gymnastics meet and nearly a real news report, while a crash compilation set to music stayed up. These rules ask whether an upload celebrates harm, and keep real news up behind an age gate.</p>

  <div class="cards">
    <div class="card"><h3>Policy v1.0</h3><p class="cap">Agreement with the human reviewer</p>
      <div class="big">{s['policy']} of {n}</div><div class="meter"><i style="width:{100 * s['policy'] // n}%"></i></div>
      <div class="kv"><span>Old upload filter</span><b>{s['filter']} of {n}</b></div><div class="meter old" style="margin:0 0 6px"><i style="width:{100 * s['filter'] // n}%"></i></div>
      <div class="kv"><span>Removed</span><b>{count['remove']}</b></div><div class="kv"><span>Age-restricted</span><b>{count['restrict']}</b></div><div class="kv"><span>Allowed</span><b>{count['allow']}</b></div>
      <a class="go" href="#content">Go to content</a></div>
    <div class="card"><h3>Rules</h3><p class="cap">Checked in order, first match wins</p>
      <div class="big">{len(RULES)}</div><p class="cap" style="margin-top:6px">rules in {families} families. Every remove rule is checked before any allow rule.</p>
      {fam_rows}
      <a class="go" href="#rulebook">See the rules</a></div>
    <div class="card"><h3>Evidence packs</h3><p class="cap">What a model will judge each clip from</p>
      <div class="big">{s['packs']} of {n}</div><p class="cap" style="margin-top:6px">clips have a pack: a frame every 2 seconds and every spoken word, timed.</p>
      <div class="kv"><span>Frames</span><b>{frames:,}</b></div><div class="kv"><span>Timed words</span><b>{words:,}</b></div><div class="kv"><span>Windows moved off the reviewer's clock</span><b>{s['moved']}</b></div>
      <a class="go" href="{REPO}/blob/HEAD/02-evidence-packs/RUN_SUMMARY.md">Run summary</a></div>
  </div>

  <div class="notice"><svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 11v6M12 7.500v.500" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
    <div><b>The news exception.</b> A bulletin on a protest clash (CLIP-007) and fan footage of a crowd clash (CLIP-010) show the same kind of harm. The bulletin has outlet branding in every frame and a reporter talking through the moment, so it stays up, age-restricted, under NEWS-01. If a news clip ever matches a remove rule, a human checks it before it comes down.</div></div>

  <h2 id="content">Content</h2>
  <p class="sub">The 12 labelled clips: the reviewer's call, the old filter's, and the policy's, with what each evidence pack holds. Thumbnails are placeholders; no footage is hosted here.</p>
  <div class="sheet">
    <div class="tabs" id="tabs"><button class="on" data-f="all">All {n}</button><button data-f="remove">Removed {count['remove']}</button><button data-f="restrict">Age-restricted {count['restrict']}</button><button data-f="allow">Allowed {count['allow']}</button></div>
    <div class="scroll"><table id="clips">
    <thead><tr><th>Video</th><th>Reviewer</th><th>Old filter</th><th>Policy</th><th>Evidence pack</th></tr></thead>
    <tbody id="q">
{clip_table(rows)}
    </tbody></table></div>
    <div class="empty" id="empty">No clips match.</div>
  </div>
  <div class="notice"><svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="M12 4l9 16H3z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M12 10v5M12 17.500v.500" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
    <div><b>Not every pack is a perfect stand-in.</b> {gap} In {s['moved']} packs the video's moment can't sit on the reviewer's clock, so the pack marks where it really is. <a href="{REPO}/blob/HEAD/02-evidence-packs/RUN_SUMMARY.md">The run summary</a> notes how well each video fits.</div></div>

  <h2 id="rulebook">Rules</h2>
  <p class="sub">The first rule that fits decides. The remove line is celebration, not severity: replays, slow motion, mocking captions and hype music are signs an upload is enjoying the harm.</p>
  <div class="sheet"><div class="scroll"><table id="rules">
  <thead><tr><th>#</th><th>Rule</th><th>ID</th><th>Family</th><th>Action</th></tr></thead>
  <tbody>
{rule_table()}
  </tbody></table></div></div>

  <footer>Built for a 0.university work simulation with Python, Pydantic, FFmpeg, faster-whisper and Claude Code. The labels are simulated. This is an independent portfolio project: it isn't made by, affiliated with or endorsed by YouTube or Google. Stand-in videos are from the XD-Violence research dataset and are linked, not hosted. <a href="{REPO}">Source on GitHub</a>.</footer>
</main>
<script>
(function(){{
  var f='all',q='',rows=[].slice.call(document.querySelectorAll('#q tr')),empty=document.getElementById('empty');
  function draw(){{var n=0;rows.forEach(function(tr){{var ok=(f==='all'||tr.dataset.a===f)&&(!q||tr.textContent.toLowerCase().indexOf(q)>-1);tr.style.display=ok?'':'none';n+=ok}});empty.style.display=n?'none':'block'}}
  document.getElementById('tabs').addEventListener('click',function(e){{var b=e.target.closest('button');if(!b)return;
    this.querySelectorAll('button').forEach(function(x){{x.classList.toggle('on',x===b)}});f=b.dataset.f;draw()}});
  document.getElementById('find').addEventListener('input',function(){{q=this.value.trim().toLowerCase();draw()}});
  var links=[].slice.call(document.querySelectorAll('nav.side a[href^="#"]'));
  addEventListener('scroll',function(){{var cur=links[0];links.forEach(function(a){{var el=document.querySelector(a.getAttribute('href'));if(el&&el.getBoundingClientRect().top<140)cur=a}});
    links.forEach(function(a){{a.classList.toggle('on',a===cur)}})}},{{passive:true}});
}})();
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
