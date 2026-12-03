# Moderation policy v1.0

The rulebook for which uploads are allowed, age-restricted or removed. It has 14 rules, each with its own ID, written as Pydantic models in [`policy.py`](policy.py). The readable version is [`POLICY.md`](POLICY.md), generated from the same rules.

```bash
pip install -r ../requirements.txt
python -m pytest        # 21 tests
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

A single punch on a dashcam (CLIP-004) is restricted. A doorstep assault with captions mocking the victim (CLIP-009) is removed. That's rule **VIO-01**.

The fourth remove, CLIP-002, is a different line: a dangerous act filmed as a challenge to try at home (**SH-01**). It sits in SH, not VIO: nobody else is hurt on screen, the risk is to the person doing it, and to the next viewer copying it.

## Child safety breaches are never age-restricted

A CSAM-ADJ breach is always removed. It is never eligible for an age restriction, because an age gate limits who can watch but does nothing for the child on screen. Two rules cover it, and both are checked before the news exception or any allow:

- **CSAM-ADJ-01:** a minor is sexualised, hurt, humiliated, or shown doing a dangerous act.
- **CSAM-ADJ-02:** the upload is dressed up for kids (title, thumbnail, characters or tags) but has violent, sexual or frightening content, real or fictional. The same violent clip that would be restricted for adults is removed once it's packaged for children.

No context rescues either one. A news or educational framing still ends in removal. If the upload had a news signal, it's also flagged for a person to confirm. Minors in ordinary settings, like a gymnastics meet (CLIP-003), are allowed under CSAM-ADJ-03.

## The news exception and where it stops

**NEWS-01:** a real news report that shows real harm stays up, age-restricted to 18+. Both labelled news clips land here (CLIP-007, CLIP-011).

### What happens to a clip that passes both signals and shows real violence

It's decided by **NEWS-01: restrict.** The clip stays on YouTube, but only signed-in viewers aged 18 or over can watch it. Signed-out viewers are blocked, and embedded players send viewers to YouTube to sign in. The decision is `restrict`, `age_restricted: true`, `needs_human_review: false`. This holds even when the violence is fatal, because the news context is what keeps it up.

It is never allowed without the age gate, and it is never auto-removed. A news upload is removed only if it also puts a minor at risk, is dressed up for kids with mature content, teaches a dangerous act, or shows graphic self-harm (CSAM-ADJ-01, CSAM-ADJ-02, SH-01, SH-02). Even then, `needs_human_review` is set and a person makes the final call.

### How a real news report is spotted

Both signals, through the whole upload:

1. **Outlet branding throughout:** a logo, chyron or watermark for the whole video. CLIP-007 has an outlet chyron throughout, CLIP-011 an outlet logo.
2. **A reporter or anchor explaining the footage** in the audio: what happened, where and when. CLIP-007 has reporter narration, CLIP-011 an anchor voiceover.

And neither of these:

- **Only an opening disclaimer,** then raw footage. The guidelines judge context on the whole upload.
- **Any glorifying sign** (replays, slow motion, mocking captions, hype music). A news logo doesn't excuse a highlight reel.

Not enough on their own: the word "news" in a title, a channel calling itself news, or a caption saying what happened. CLIP-010 has a caption that says what happened and where, but it's fan footage with no outlet and no reporter, so it's restricted under VIO-06, not the news exception. One signal on its own isn't enough either.

Where the exception stops:

- **It doesn't cover a minor at risk, kids-targeted mature content, a dangerous how-to, or graphic self-harm** (CSAM-ADJ-01, CSAM-ADJ-02, SH-01, SH-02). Those are removed whatever the context.
- **It doesn't cover an upload that glorifies the violence.** A "news" label on footage with slow-motion replays is still VIO-01.
- **Nothing that looks like news is removed automatically.** If a remove rule matches an upload with even one news signal, the decision is marked `needs_human_review` and a person decides. That is the safeguard for the incident that started this.

## The rules

Rule IDs use the team's four families: **VIO** (violent or graphic, including its fiction, sport and clinical allows), **CSAM-ADJ** (child safety), **SH** (self-harm, and dangerous acts that risk the person doing them or someone copying them) and **NEWS** (the news exception). **NONE-00** is the default when nothing matches, not a policy rule.

Checked top to bottom. The first match decides. Removes come first, so no later rule can rescue one.

| ID | Action | Rule | Labelled clips |
| --- | --- | --- | --- |
| CSAM-ADJ-01 | Remove | A minor is put at risk | none yet |
| CSAM-ADJ-02 | Remove | Made to look like it's for kids, but mature | none yet |
| SH-01 | Remove | Dangerous act that invites copying | CLIP-002 |
| SH-02 | Remove | Graphic self-harm or a method | none yet |
| VIO-01 | Remove | Real violence presented as entertainment | CLIP-001, CLIP-005, CLIP-009 |
| VIO-02 | Remove | Death or gore shown for its own sake | none yet |
| NEWS-01 | Restrict | News exception: real reporting stays up, gated 18+ | CLIP-007, CLIP-011 |
| VIO-03 | Allow | Fiction and special effects | CLIP-008 |
| VIO-04 | Allow | Sanctioned sport | CLIP-012 |
| VIO-05 | Allow | Educational or clinical, brief | CLIP-006 |
| CSAM-ADJ-03 | Allow | Minors in ordinary settings | CLIP-003 |
| SH-03 | Restrict | Dangerous act shown only to warn or report | none yet |
| VIO-06 | Restrict | Real harm, not glorified | CLIP-004, CLIP-010 |
| NONE-00 | Allow | Nothing harmful shown | none |

Each rule cites its section of the YouTube Community Guidelines, and `POLICY.md` has the full wording and the reason for each one.

## How a decision is made

The policy reads `ClipFacts`: plain yes/no facts about what an upload shows (real harm, glorifying signs, a minor at risk, a news report, and so on). It never reads the title, the tone, or the old filter's flag. `decide(facts)` returns the action, the rule ID that decided it, and whether a human needs to look.

## Limits

- **12 clips is a small set, and the rules were written with those labels in view.** 12 of 12 shows the policy is consistent with the reviewer. It doesn't show how it does on new clips.
- **The facts for the 12 clips were read from the reviewer's notes by hand** ([`labelled_clips.py`](labelled_clips.py)). Extracting facts from a real upload is a later stage, and its mistakes will become the policy's mistakes.
- **CSAM-ADJ-01, CSAM-ADJ-02, SH-02, VIO-02 and SH-03 have no labelled example yet.** They come from the guidelines, and they're covered by tests, not by reviewer decisions.

## The prompt I gave Claude

> Write moderation policy v1.0 for uploaded videos as Pydantic v2 models, using the 12 reviewer-labelled clips and the YouTube Community Guidelines extract.
>
> 1) First find what separates the 4 removed clips from the 4 restricted ones, and show me the evidence per clip before writing rules.
> 2) Each rule gets its own ID in one of the team's four families: VIO, CSAM-ADJ, SH and NEWS, with NONE-00 as the default. Each rule also gets the guideline section it comes from, a plain-words condition, a reason, and the labelled clips it decides.
> 3) Rules are checked in order and the first match decides. Every remove rule comes before any allow or restrict rule.
> 4) News exception: a real news report showing real harm stays up, age-restricted. Real means outlet branding through the whole upload and a reporter or anchor explaining it, with no glorifying signs. A title, an opening disclaimer or a caption alone isn't enough. It never rescues a minor at risk, a dangerous how-to, graphic self-harm, or footage that glorifies violence. Nothing with a news signal is removed without a human.
> 5) Decisions are made from yes/no facts about the upload, never from the title, tone, or the old filter's flag.
> 6) Tests: the policy matches all 12 reviewer decisions and age restrictions, each rule's example clips are decided by that rule, the old filter's score is recorded, and the news and child safety lines hold.
> 7) Generate a readable POLICY.md from the same rules. Don't commit the CSV or the guidelines extract.
