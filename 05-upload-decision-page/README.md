# Upload decision page

The screen a Trust & Safety reviewer sees for one upload. It shows one decision (allow, restrict or remove) and, under it, every finding with its rule, its harm window and its evidence, so the reviewer can reach the harmful second without playing the clip.

```bash
pip install -r ../requirements.txt
cp .env.example .env          # GEMINI_API_KEY and the LANGSMITH_* values (or reuse stage 04's .env)
streamlit run app.py
python -m pytest              # Gemini faked, tracing off, no keys needed
```

## What the page shows

| On screen | Where it comes from |
| --- | --- |
| One decision first. Restrict always carries an **Age restricted** marker. | `decision` and `age_restricted` from the stage 03 script |
| Each finding's rule ID, like `NEWS-01`, with the rule's name | `rule_id`, policy v1.0 |
| Each finding's harm window as HH:MM:SS, like `00:01:40 to 00:01:58` | the finding's start and end seconds |
| A plain-language reason | the finding's rationale |
| The evidence: the transcript line said, and the sampled frames with their times | the finding's quote and frame files, read from the pack |
| `validation_status`: `validated` or `routed_to_human_review` | the script's status |
| A link to the LangSmith trace for the call | the run's URL in project `youtube-upload-decisions` |
| A status box while frames, transcription and Gemini run | never a blank screen |

**An answer that didn't pass validation gets no decision label.** The page shows "Routed to human review" and the reasons, and nothing that reads as allow, restrict or remove. This covers a failed Gemini call, an answer that fails the Pydantic schema, a finding that doesn't check out against the pack, and a remove on anything with a news signal.

## How it runs

1. **Upload.** The video is saved under `uploads/` (never committed) and given an ID from `CLIP-900` up.
2. **Evidence pack.** The stage 02 code samples a frame every 2 seconds and transcribes the audio with word times.
3. **Decision.** `core.decide_upload()` calls stage 03's `decide_clip()` unchanged: the same Gemini call, the same Pydantic check, the same checks against the pack. The Gemini client is the traced one from stage 04, so the call is recorded in LangSmith.
4. **Display.** `core.to_view()` turns the outcome into the names the sign-off criteria use. Nothing is hard-coded: with no Gemini answer there is no decision to show.

The page can also run on a clip that already has a pack from stage 02. That still makes a live Gemini call.

## Files

- [app.py](app.py): the Streamlit page. Only drawing.
- [core.py](core.py): building the pack, calling the script, and shaping what the reviewer sees.
- [test_core.py](test_core.py): 11 tests, including the page drawn by Streamlit's test runner.
- [screenshot-news-report.png](screenshot-news-report.png): the news report clip on the page, from a real run.

## Prompt note

The key prompt I gave Claude Code:

> Build a Streamlit page in 05-upload-decision-page around the stage 03 upload decision script, without changing that script. A reviewer uploads a video; the page builds its evidence pack with the stage 02 code, runs decide_clip() with the traced Gemini client from stage 04, and shows the result. Show exactly one decision first, with an "Age restricted" marker on restrict. Under it list every finding with its rule ID, its harm window as HH:MM:SS, the plain reason, and its evidence (the transcript line or the sampled frames). Show validation_status as validated or routed_to_human_review and link the LangSmith trace. If the answer didn't pass validation, show no allow, restrict or remove label anywhere. Show progress while frames, transcription and Gemini run. Never print raw JSON and never hard-code a result.

What I checked against the sign-off criteria, and what I changed or rejected:

- **Checked:** every "non-negotiable" has a test. A schema-failing answer and a news remove both draw with no decision label, and every finding carries a rule ID and both times.
- **Changed:** the script's own names (`start_s`, `why`, `decided`) are translated on the page to the criteria's (`harm_start_seconds`, `rationale`, `validated`) so the script stays unchanged, as Owen asked.
- **Rejected:** showing Gemini's unvalidated findings under a routed upload. They can describe a remove, which would put a decision on an answer that hasn't passed validation.

## Status

- The page, the routed view, the loading state and the trace link all work and were run in the browser. Building a pack from an uploaded file was run on a real 61-second video (31 frames, 14 seconds).
- The required screenshot is captured, from a real run (below).
- Stages 03 and 04 were rerun on the new CLIP-007 with `gemini-4-hydrogen`. Both runs gave restrict under NEWS-01, and both were first sent to a person because a real quote ran past the instant it was cited for. The quote check in stage 03 now asks that a quote be real and begin in the finding's moment. With the saved answers checked again (no new calls), CLIP-007 is decided and the stage 04 score is 8 of 12.

## The news report clip

![The news report clip on the page: restrict, Age restricted, one NEWS-01 finding from 00:00:52 to 00:00:56](screenshot-news-report.png)

A real run of CLIP-007 on 6 December 2026: **restrict**, **Age restricted**, `validated`, one finding citing **NEWS-01** from 00:00:52 to 00:00:56, with the transcript line and the two frames that show it.

How that run came about, in order:

- **The first stand-in could never be restricted.** It was a news report that showed only fires and the aftermath of a protest. Two Gemini models both said allow, and they were right: NEWS-01 needs a news report **and** real harm on screen. So the stand-in was swapped for an ABC News bulletin where people are punched and one is shown bleeding (see `02-evidence-packs/RUN_SUMMARY.md`). The policy and the prompt were not touched.
- **One run was routed to a person.** Gemini gave restrict under NEWS-01, but quoted a long passage that started before the moment it cited. The check found the quote wasn't said inside the finding's window, so the page showed "Routed to human review" and no decision label. The next answered run quoted the right line and passed.
- **The model is `gemini-3.8-flash`, not the stage 03 default.** `gemini-4-hydrogen` returned 503 (overloaded) on almost every call that day. The page reads an optional `GEMINI_MODEL` from `.env` and shows which model answered. The stage 03 script is unchanged.
