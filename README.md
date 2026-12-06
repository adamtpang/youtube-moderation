# YouTube Moderation

An upload filter almost took down a real news report. This repo builds the rules and tools that decide which uploaded videos are allowed, age-restricted or removed, one stage at a time.

Built for a 0.university work simulation, with Python, Pydantic, FFmpeg, faster-whisper, the Gemini API and Claude Code. The data is simulated, and this project isn't affiliated with or endorsed by YouTube.

**Site:** [youtube-moderation.vercel.app](https://youtube-moderation.vercel.app)

## Results so far

- The old filter agreed with a human reviewer on **4 of 12** labelled clips. Moderation policy v1.0 agrees on **12 of 12**.
- The line between remove and restrict is whether an upload **celebrates** real harm, not how severe it is.
- A real news report stays up, age-restricted, and is **never removed without a human**.

## Stages

| Stage | What it does |
| --- | --- |
| [01 Moderation policy](01-moderation-policy/) | Policy v1.0: 14 rules in four families (VIO, CSAM-ADJ, SH, NEWS), as Pydantic models, each tied to the Community Guidelines. Includes the news exception and the remove line. [Read the policy](01-moderation-policy/POLICY.md). |
| [02 Evidence packs](02-evidence-packs/) | One script turns each video into a pack: a frame every 2 seconds and every spoken word with its exact seconds, on the same clock as the reviewer's harm window. Videos come from the XD-Violence dataset. [What each video must show](02-evidence-packs/MUST_SHOW.md). [Run summary](02-evidence-packs/RUN_SUMMARY.md): 12 of 12 packs built. |
| [03 Upload decision](03-upload-decision/) | A script sends one pack and the policy to the Gemini API and gets back allow, restrict or remove. Every finding cites a rule, a moment in clip seconds, the frames and any words said. Anything messy, unchecked or a news remove goes to a person. |
| [04 Clip decision report](04-clip-decision-report/) | All 12 clips through the filter, every Gemini call traced in LangSmith, each decision scored against Lena's label. Target: 11 of 12 matches and no news report taken down. [The report](04-clip-decision-report/REPORT.md). |
| [05 Upload decision page](05-upload-decision-page/) | A Streamlit page for one upload: one decision, then every finding with its rule, its harm window as HH:MM:SS and its evidence. It calls the stage 03 script unchanged, and an answer that didn't pass validation shows no decision label. |

## Run it

```bash
pip install -r requirements.txt
python -m pytest
```

The labelled clips and the guidelines extract are simulation data and are not in the repo. Tests that need them skip without them.
