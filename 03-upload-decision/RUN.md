# A real run: CLIP-007

What the script handed back on a real clip, with `gemini-4-hydrogen`. The full answer, including Gemini's raw reply, is in [results/CLIP-007.json](results/CLIP-007.json).

## What went in

```
$ python decide.py --dry-run CLIP-007
CLIP-007: 65 frames (1147 KB of images), 27 transcript lines
```

The pack text sent to Gemini has the clip ID, length, audio label and timed transcript, then the 65 frames, each after its label. It contains none of Lena's labels: no decision, no rule, no harm window, no title. A test (`test_the_prompt_never_shows_the_reviewers_answers`) checks this on every run.

## What came back

```
$ python decide.py CLIP-007
CLIP-007: decided, allow under NONE-00, 0 finding(s)
```

Gemini saw both news signals (Al Jazeera branding throughout, a reporter narrating) and judged that the night footage of fires, smoke and riot police from a distance, then the cleanup, shows no real harm. With no harm, the news exception (NEWS-01) doesn't apply, so it fell through to NONE-00.

**Lena's call was restrict under NEWS-01.** So this is a disagreement, and an honest one to show:

1. **The stand-in is weak.** Lena's clip shows a protest clash. The Al Jazeera piece that stands in for it is mostly about the protests' economic impact, with fires and cleanup but no one visibly hurt (see the note in `02-evidence-packs/sources.csv`).
2. **The policy leaves a gap.** "Real harm" doesn't say whether rioting and fires count, or only injuries. Lena and Gemini read it differently.
3. **NONE-00 needs no findings,** so an "allow, nothing harmful" answer can't be checked against the pack the way the other calls can.

The prompt was not tuned to make Gemini agree with Lena. The next stage scores Gemini against her labels, and that score only means something if her answers never shaped the prompt.

## Tests

`python -m pytest` in this folder: 22 passed. Gemini is faked, so they run without a key. They cover a clean answer being decided, and every way an answer goes to a person: broken JSON, a missing field, an empty answer, a failed call, a decision that isn't the rule's action, no finding for the deciding rule, a frame that isn't in the pack or is from another moment, a moment past the end, an end before the start, an invented quote, and a remove on news.
