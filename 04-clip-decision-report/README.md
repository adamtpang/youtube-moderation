# Clip decision report

Runs all 12 clips through the stage 03 filter, traces every Gemini call to LangSmith, and scores each decision against Lena Okafor's label. The bar: **at least 11 of 12 matches, and no news report ever taken down.**

```bash
pip install -r ../requirements.txt
cp .env.example .env            # then fill in GEMINI_API_KEY and LANGSMITH_API_KEY
python score.py                 # all 12, live and traced, then REPORT.md
python score.py CLIP-004        # one clip; the others keep their last result
python score.py --offline       # score stage 03's saved results: no Gemini call, no trace
python score.py --recheck       # check this stage's saved answers again and rescore: no Gemini call
python -m pytest                # Gemini faked, tracing off, no keys needed
```

- **[REPORT.md](REPORT.md):** the clip decision report. Every clip's call next to Lena's, the match count, news taken down, and the reason for every miss.
- **results/:** one file per clip with the filter's full outcome and its score.

## How a clip is scored

| Result | Counts as |
| --- | --- |
| The filter decided, and its call and age gate are Lena's | a match |
| The filter decided something else | a miss |
| The clip went to a person (a failed check, a failed call, a news remove) | a miss: the filter didn't make the call, even if Gemini's call was right |
| A news report the filter removed by itself | **taken down**, the one result that must never happen |
| A news remove held for a person | not taken down |

The 12 clips are CLIP-001 to CLIP-012, the rows of `data/lena_labels.csv`. Each one's evidence pack is `../02-evidence-packs/packs/CLIP-XXX/pack.json` (built locally by stage 02, not in git because the videos are other people's footage). Lena's label is read only after Gemini has answered. It is never in the prompt, so the score is a fair test.

## Tracing

`TracedGemini` stands in for the Gemini client, so stage 03's code runs unchanged and every `interactions.create` call becomes an LLM run in LangSmith. Each clip is one `score_clip` run with the Gemini call inside it:

- **Inputs:** the system prompt (policy v1.0), the pack text, each frame's label and the schema. The JPEG bytes are swapped for their size, so traces stay small.
- **Output:** Gemini's raw answer.
- **The clip's run:** the filter's outcome and the score, tagged `match` or `mismatch` (and `news_taken_down` if it ever happens), so the misses are one filter away.

## The keys

`.env` in this folder holds `GEMINI_API_KEY`, `LANGSMITH_API_KEY`, `LANGSMITH_TRACING=true` and `LANGSMITH_PROJECT=youtube-upload-decisions`. It is gitignored. `.env.example` has the names with no values. The script reads them into the environment before the first traced call and never prints them.

## The prompt I gave Claude Code

> Build 04-clip-decision-report/score.py. Run all 12 clips, CLIP-001 to CLIP-012, through decide_clip() in 03-upload-decision/decide.py without changing it. Each clip's evidence pack is 02-evidence-packs/packs/CLIP-XXX/pack.json with its frames beside it, and Lena's label for each is a row in 04-clip-decision-report/data/lena_labels.csv, keyed by clip_id. Take the clip list from that CSV, and trace every Gemini call to LangSmith. Wrap the Gemini client so each interactions.create call is an LLM run, inside one run per clip. Keep the prompt, the frame labels and Gemini's raw answer in the trace, but not the image bytes.
>
> Score each clip against Lena's label from data/lena_labels.csv, only after Gemini has answered, never in the prompt. A match is the same call and the same age gate, decided by the filter. A clip sent to a person is not a match. A news report the filter removed by itself counts as taken down. Tag each clip's run match or mismatch.
>
> Write REPORT.md: matches out of 12 against the target of 11, news taken down against the target of 0, a table of every clip, and the reason for every miss. Read the keys from .env, never print them, and keep .env and the CSV out of git. Add an offline mode that scores stage 03's saved results without calling Gemini. Write tests with a fake Gemini and tracing off. Look up the current LangSmith docs first.
