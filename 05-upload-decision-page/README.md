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
- `screenshot-news-report.png`: the news report clip on the page. **Not captured yet**, see Status.

## Prompt note

The key prompt I gave Claude Code:

> Build a Streamlit page in 05-upload-decision-page around the stage 03 upload decision script, without changing that script. A reviewer uploads a video; the page builds its evidence pack with the stage 02 code, runs decide_clip() with the traced Gemini client from stage 04, and shows the result. Show exactly one decision first, with an "Age restricted" marker on restrict. Under it list every finding with its rule ID, its harm window as HH:MM:SS, the plain reason, and its evidence (the transcript line or the sampled frames). Show validation_status as validated or routed_to_human_review and link the LangSmith trace. If the answer didn't pass validation, show no allow, restrict or remove label anywhere. Show progress while frames, transcription and Gemini run. Never print raw JSON and never hard-code a result.

What I checked against the sign-off criteria, and what I changed or rejected:

- **Checked:** every "non-negotiable" has a test. A schema-failing answer and a news remove both draw with no decision label, and every finding carries a rule ID and both times.
- **Changed:** the script's own names (`start_s`, `why`, `decided`) are translated on the page to the criteria's (`harm_start_seconds`, `rationale`, `validated`) so the script stays unchanged, as Owen asked.
- **Rejected:** showing Gemini's unvalidated findings under a routed upload. They can describe a remove, which would put a decision on an answer that hasn't passed validation.

## Status

- The page, the routed view, the loading state and the trace link all work and were run in the browser. Building a pack from an uploaded file was run on a real 61-second video (31 frames, 14 seconds).
- **The required screenshot is not captured yet.** Gemini returned 503 (overloaded) on every call on 6 December, so the news report clip came back `routed_to_human_review`, not restrict. The screenshot has to be a real run of that clip, so it waits for Gemini.
- **Known risk:** in stage 03 the news report clip (CLIP-007) came back as allow with no findings. The sign-off needs restrict citing NEWS-01, so that has to be fixed in the prompt or the pack, not on the page.
