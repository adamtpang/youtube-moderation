# Upload decision script

One script asks the Gemini API to judge one upload. It sends the clip's evidence pack (stage 02) and moderation policy v1.0 (stage 01), and gets back one of three calls: **allow, restrict or remove**. Every finding points at a moment in the clip and the rule it matches. If the answer comes back messy or incomplete, or a finding doesn't check out, the clip goes to a person instead.

```bash
pip install -r ../requirements.txt
cp .env.example .env                  # then paste your Gemini key into .env
python decide.py --dry-run            # builds every prompt, calls nothing
python decide.py CLIP-007             # one clip
python decide.py                      # all 12
python summarize_decisions.py         # writes RESULTS.md
python -m pytest                      # 20 tests, Gemini faked, no key needed
```

Each result is written to `results/<clip_id>.json` with a status, `decided` or `human_review`, the reasons, and Gemini's raw answer.

- **[RESULTS.md](RESULTS.md):** all 12 clips, Gemini's call next to Lena's.
- **[RUN.md](RUN.md):** one clip, CLIP-007, step by step: what went in and what came back.

## What every finding must include

The schema is in [finding.py](finding.py) and is sent to Gemini as the response format, so the answer has to fit it.

| Field | Why a reviewer needs it |
| --- | --- |
| `rule_id` | Which of the 14 policy rules this moment matches. Only real rule IDs are allowed. |
| `start_s`, `end_s` | When it happens, in clip seconds: the same clock as the pack and Lena's labels. |
| `frames` | The frame files that show it, like `CLIP-007_t0100s.jpg`. A person can open them. |
| `quote` | The exact words said, when they matter (a host saying "try this"). Empty if nothing relevant is said. |
| `shows` | What is on screen or heard, in plain words. |
| `why` | Why the moment meets the rule's condition. |

Around the findings, the answer gives the decision, the deciding rule, `age_restricted`, both news signals (outlet branding throughout, reporter narration) and a one-line summary.

## When a person decides instead

Fitting the schema isn't enough. `check()` in [decide.py](decide.py) tests every answer against the pack itself. Any one of these sends the clip to `human_review`:

- The call fails (network, quota, a safety block, a timeout) or the answer is empty. Each call gets one attempt: a quota error fails at once instead of the SDK retrying for hours.
- The answer doesn't fit the schema: a field missing, a made-up rule ID, broken JSON.
- The decision isn't the deciding rule's action, or `age_restricted` doesn't match it.
- No finding cites the deciding rule.
- A finding is outside the clip, cites a frame that isn't in the pack, or cites a frame from a different moment.
- A quote isn't in the trusted transcript, or doesn't begin in the finding's moment. It may run past the moment: Gemini often cites one instant and quotes the whole sentence that starts there. Lines Whisper probably invented don't count.
- **News safeguard:** a remove on an upload with either news signal. Policy v1.0 says no news report is removed without a person.

The script never retries to get a cleaner answer. A messy answer is a signal, so a person sees it.

## What Gemini sees, and what it never sees

It sees the policy (the 14 rules in order, first match decides), the news test, every frame labelled with its file name and time, and the transcript in short lines of 6 seconds or less, built from each word's own time, with unreliable lines marked. Whisper's own lines can run for a minute in a noisy clip, which left Gemini guessing where inside that minute a word was said.

It never sees Lena's decision, her harm window, the upload's title or category, or the old filter's flag. The harm window is in `pack.json` because stage 02 used it to mark frames, so the prompt leaves it out on purpose. The next stage checks Gemini's calls against Lena's labels, and that check means nothing if her answers were in the prompt.

Frames are shrunk to 384x216 before sending, so each costs one image tile. The biggest pack, CLIP-010 with 178 frames, is about 3.6 MB of images, well under Gemini's 20 MB request limit.

## The key

The Gemini key lives in `.env` (`GEMINI_API_KEY=...`), which is gitignored. The code reads it from there or from the environment and never prints it. `.env.example` shows the format with no key in it.

## The prompt I gave Claude Code

> Write decide.py in 03-upload-decision. For one clip, it sends that clip's evidence pack from stage 02 (every frame, labelled with its file name and clip time, plus the timed transcript) and policy v1.0 from stage 01 to the Gemini API, and asks for allow, restrict or remove.
>
> Make Gemini answer in a Pydantic schema. Each finding has the rule ID, start and end in clip seconds, the frame files that show it, the exact words said if they matter, what's shown, and why it fits the rule. The answer also has the decision, the deciding rule, age_restricted and the two news signals.
>
> Then check every answer against the pack: real frames at the right time, quotes really in the transcript, the decision matching the rule's action. If the call fails, the answer doesn't fit the schema or any check fails, don't retry and never default to allow. Mark it human_review with the reasons and save Gemini's raw answer next to it. A remove on anything with a news signal always goes to a person.
>
> Never put Lena's labels, her harm window, the title or the old filter flag in the prompt, because next stage we score Gemini against her. Read the key from .env, never print it. Write tests with a fake Gemini so they run without a key. Look up the current Gemini docs first, don't go from memory.

## Model

`gemini-4-hydrogen` by default: fast and cheap, with image input and structured output. `--model gemini-4-neon` or `gemini-4-carbon` for a stronger model.
