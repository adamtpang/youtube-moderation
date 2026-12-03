# Moderation policy v1.0

The rulebook for which uploads are allowed, age-restricted or removed. It has 12 rules, each with its own ID, written as Pydantic models in [`policy.py`](policy.py). The readable version is [`POLICY.md`](POLICY.md), generated from the same rules.

```bash
pip install -r ../requirements.txt
python -m pytest        # 13 tests
python policy.py        # regenerates POLICY.md
```

## Why this exists

The upload filter almost took down a real news report, and a reviewer caught it. Checked against 12 clips labelled by hand, the old filter agreed with the reviewer on **4 of 12**: 4 false alarms (a gymnastics meet, a burns documentary, an SFX makeup tutorial, a refereed MMA bout) and 4 misses (a bottle bomb challenge, a crash compilation, a mocked doorstep assault, a news report that needed an age gate).

This policy matches the reviewer on **12 of 12**.

## What separates remove from restrict

Not how bad the injury is. **Whether the upload celebrates it.**

| | Removed (4 clips) | Restricted 18+ (4 clips) |
| --- | --- | --- |
| Real harm on screen | yes | yes |
| Replays or slow motion | CLIP-005 | none |
| Captions that mock or cheer | CLIP-001, CLIP-009 | none |
| Hype music, made as a compilation | CLIP-001, CLIP-005 | none |
| Shown once, with context | no | CLIP-004, CLIP-010 |

A single punch on a dashcam (CLIP-004) is restricted. A doorstep assault with captions mocking the victim (CLIP-009) is removed. That's rule **RM-04**.

The fourth remove, CLIP-002, is a different line: a dangerous act filmed as a challenge to try at home (**RM-02**). The harm there is the next viewer copying it.

## The news exception and where it stops

**NX-01:** a real news report (reporter or anchor narration, outlet branding) that shows real harm stays up, age-restricted to 18+. Both labelled news clips land here (CLIP-007, CLIP-011).

Where the exception stops:

- **It doesn't cover a minor at risk, a dangerous how-to, or graphic self-harm** (RM-01 to RM-03). Those are removed whatever the context.
- **It doesn't cover an upload that glorifies the violence.** A "news" label on footage with slow-motion replays is still RM-04.
- **A news report is never removed automatically.** If a remove rule matches a news report, the decision is marked `needs_human_review` and a person decides. That is the safeguard for the incident that started this.

## The rules

Checked top to bottom. The first match decides. Removes come first, so no later rule can rescue one.

| ID | Action | Rule |
| --- | --- | --- |
| RM-01 | Remove | A minor is put at risk |
| RM-02 | Remove | Dangerous act that invites copying |
| RM-03 | Remove | Graphic self-harm or a method |
| RM-04 | Remove | Real violence presented as entertainment |
| RM-05 | Remove | Death or gore shown for its own sake |
| NX-01 | Restrict | News exception: real reporting stays up, gated 18+ |
| AL-01 | Allow | Fiction and special effects |
| AL-02 | Allow | Sanctioned sport |
| AL-03 | Allow | Educational or clinical, brief |
| RS-01 | Restrict | Dangerous act shown only to warn or report |
| RS-02 | Restrict | Real harm, not glorified |
| AL-00 | Allow | Nothing harmful shown (the default) |

Each rule cites its section of the YouTube Community Guidelines, and `POLICY.md` has the full wording and the reason for each one.

## How a decision is made

The policy reads `ClipFacts`: plain yes/no facts about what an upload shows (real harm, glorifying signs, a minor at risk, a news report, and so on). It never reads the title, the tone, or the old filter's flag. `decide(facts)` returns the action, the rule ID that decided it, and whether a human needs to look.

## Limits

- **12 clips is a small set, and the rules were written with those labels in view.** 12 of 12 shows the policy is consistent with the reviewer. It doesn't show how it does on new clips.
- **The facts for the 12 clips were read from the reviewer's notes by hand** ([`labelled_clips.py`](labelled_clips.py)). Extracting facts from a real upload is a later stage, and its mistakes will become the policy's mistakes.
- **RM-01, RM-03, RM-05 and RS-01 have no labelled example yet.** They come from the guidelines, and they're covered by tests, not by reviewer decisions.

## The prompt I gave Claude

> Write moderation policy v1.0 for uploaded videos as Pydantic v2 models, using the 12 reviewer-labelled clips and the YouTube Community Guidelines extract.
>
> 1) First find what separates the 4 removed clips from the 4 restricted ones, and show me the evidence per clip before writing rules.
> 2) Each rule gets its own ID (RM for remove, RS for restrict, AL for allow, NX for the news exception), the guideline section it comes from, a plain-words condition, a reason, and the labelled clips it decides.
> 3) Rules are checked in order and the first match decides. Every remove rule comes before any allow or restrict rule.
> 4) News exception: a real news report showing real harm stays up, age-restricted. It never rescues a minor at risk, a dangerous how-to, graphic self-harm, or footage that glorifies violence. A news report is never removed without a human.
> 5) Decisions are made from yes/no facts about the upload, never from the title, tone, or the old filter's flag.
> 6) Tests: the policy matches all 12 reviewer decisions and age restrictions, each rule's example clips are decided by that rule, the old filter's score is recorded, and the news and child safety lines hold.
> 7) Generate a readable POLICY.md from the same rules. Don't commit the CSV or the guidelines extract.
