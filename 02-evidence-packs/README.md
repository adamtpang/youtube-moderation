# Clip evidence packs

One script turns each video into an evidence pack: a frame every 2 seconds, and every spoken word with the exact seconds it was said. A later stage has an AI model judge each clip from its pack, and every call it makes has to point back to a real moment: "frame at 1:40" or "the word 'try' at 99.2s". That's how harmful videos get caught while real news stays up.

```bash
pip install -r ../requirements.txt     # plus FFmpeg on the PATH
python must_show.py                    # writes MUST_SHOW.md from the stage 01 rules
python build_packs.py                  # builds a pack for every clip in sources.csv
python summarize_packs.py              # writes RUN_SUMMARY.md from the built packs
python -m pytest                       # 19 tests, including end to end on generated videos
```

## The run

**[RUN_SUMMARY.md](RUN_SUMMARY.md)** has the result: 12 of 12 packs built from XD-Violence videos, with the frames, words, audio label and harm window of each, and a note on how well each XD video fits its row. XD-Violence has no clinical wound footage, so CLIP-006 uses the closest fit: a narrated documentary segment about a medical recovery.

Several XD videos are shorter than the reviewer's clips, or have their moment earlier than her window. For those, `sources.csv` gives `harm_start` and `harm_end`, which mark where the moment really is in the pack's clip seconds, and the summary marks the window as moved. Every other pack uses her window as is.

## What each picked video must show

[MUST_SHOW.md](MUST_SHOW.md) lists, for each of the 12 clips, what kind of video to pick, how long, the reviewer's harm window, and what must be **visible in the frames**, **audible in the transcript**, and **absent**.

It's built from the stage 01 rule that decided each clip. A rule fires on facts, so the video has to make those facts provable from the pack. Some examples:

- **CLIP-005 (removed, VIO-01):** the crash must be replayed in slow motion inside the window, with music and no reporter. Without the replay on screen, the pack can't prove the celebration sign that got it removed.
- **CLIP-007 (restricted, NEWS-01):** outlet branding must be in every frame, and a reporter must be speaking during the window. Both news signals have to be in the pack, or a model can't tell it from fan footage.
- **CLIP-010 (restricted, VIO-06):** the opposite. It must have no outlet branding and no reporter, because it isn't news.

## How a pack marks real seconds

**Every time in a pack is in clip seconds.** 0.0 is the first frame of the clip as the reviewer saw it, the same clock as her harm window. So a pack's times line up with her labels directly.

- **Frames:** FFmpeg grabs one frame every 2 clip seconds, starting at 0.0, while the clip is still running (`fps=1/2:round=down:eof_action=pass`). The frame for second *t* is the last video frame on screen at or before *t*. A 13-second clip has 7 frames (0 to 12). A 10-second clip has 5, because nothing is on screen at exactly 10.0.
- **Frame names say the clip and the second:** `<clip_id>_t<seconds>s.jpg`, with the seconds zero-padded to 4 digits. `CLIP-004_t0072s.jpg` is CLIP-004 at 1:12, and the files sort in time order. The pack refuses to save if a file's name disagrees with its time.
- **Words:** each word has a start and end in clip seconds, from faster-whisper's word timestamps.
- **Harm window:** each frame and word inside the reviewer's window is marked `in_harm_window`, so a model can go straight to the moment that matters.
- **Trimming:** if a source video is longer than the clip, `trim_start` says where the clip starts in it. Source seconds = clip seconds + trim_start.
- **Timecodes:** each frame also has a readable `m:ss.s` timecode, like `1:40.0`.

The pack checks its own clock when it's built, and refuses to save if a frame is missing, a frame is off its 2-second slot, or words are out of order or past the end. The first real run caught FFmpeg quietly dropping the last frame of a clip.

## What a transcript line holds

Every time is in **clip seconds**, as a decimal rounded to hundredths: `4.78` means 4.78 seconds after the first frame the reviewer saw. That's the same clock as the frames (`CLIP-999_t0004s.jpg`) and the reviewer's harm window, so all three line up with no conversion.

Each **line** (a Whisper segment) holds:

| Field | Meaning |
| --- | --- |
| `start`, `end` | when the line starts and ends, in clip seconds |
| `text` | what was said |
| `no_speech_prob` | Whisper's own estimate that this stretch wasn't speech, 0 to 1 |
| `avg_logprob` | how sure Whisper was of the words; closer to 0 is surer |
| `likely_not_speech` | true when Whisper doubts it was speech, or the line is one of its known inventions |
| `in_harm_window` | true when the line overlaps the reviewer's harm window |

Each **word** holds `text`, `start` and `end` in clip seconds, Whisper's `probability` for that word, and `in_harm_window`. A real line from the example pack:

```json
{"start": 4.78, "end": 7.2, "text": "Breaking news from the city center tonight.",
 "no_speech_prob": 0.029, "avg_logprob": -0.5, "likely_not_speech": false, "in_harm_window": true}
```

`transcript.txt` shows the same lines for people, with readable times: `[0:04.8 - 0:07.2] Breaking news from the city center tonight.`

## What faster-whisper actually listens to

faster-whisper turns anything audible into timed lines: speech, but also crowds, music and engines, where it can mishear or invent lines like "Thank you for watching". Several picks have no speech at all, so a pack records how far to trust its transcript:

- **Per line:** Whisper's own `no_speech_prob` and `avg_logprob`. A line is marked `likely_not_speech` when Whisper itself doubts it was speech, or when it's one of Whisper's known invented lines.
- **Per pack:** an audio label: **speech** (real speech for at least a fifth of the clip), **sparse** (a few real words), **none** (an audio track with nothing trustworthy), or **no audio track**.
- **`trusted_words()`** returns only words from lines that look like real speech. A model citing the transcript uses these.

Each clip's spec says what it will hear and which label to expect. For example, CLIP-005's crash compilation is music only, so its label should be **none**. CLIP-007's bulletin has a reporter talking through the harm window, so it should be **speech**. Evidence that's on screen, like CLIP-001's cheering captions, lives in the frames, not the transcript.

## What's in a pack

```
packs/CLIP-007/
  frames/CLIP-007_t0000s.jpg ...   a JPEG every 2 clip seconds, named by clip second
  pack.json                every frame and word with its time, the source, the harm window
  transcript.txt           the transcript as readable lines: [0:04.8 - 0:07.2] ...
```

**How the 12 packs stay apart:** each pack's folder is named exactly the `clip_id` from the reviewer's sheet (`CLIP-001` to `CLIP-012`), and the same id is in every frame's file name and inside `pack.json`. So a frame copied out of its folder still says which clip it came from. The builder refuses a `sources.csv` row whose `clip_id` isn't in the sheet, or that appears twice, and `load_pack` refuses a `pack.json` sitting in a folder with a different name. Source videos live apart in `videos/`; both `videos/` and `packs/` are gitignored.

[example/CLIP-999](example/CLIP-999/) is a real pack built from a generated 13-second test video with a sentence spoken at 5 seconds. Whisper times the first word at 4.8 seconds. It isn't one of the 12 clips; it shows the format.

## Picking the videos

XD-Violence is shipped as large zip archives, but 2,560 of its videos are named after their YouTube source (`v=<id>__#...`), and 1,323 of those were still online. Each row's video was matched from those by its XD label and title, then downloaded with `yt-dlp` at 480p, one approved file at a time. Age-gated videos were skipped.

Each clip is picked from **XD-Violence**, a public research dataset of 4,754 untrimmed videos with audio in six violence categories (Abuse, Car Accident, Explosion, Fighting, Riot, Shooting) plus normal videos. MUST_SHOW.md names the category for each row. XD's category is only where to look: the decision still comes from the stage 01 policy, so a refereed bout from XD's Fighting category is still allowed (VIO-04).

`sources.csv` lists, per clip, the local video file, its YouTube source, its licence, its XD label, `trim_start`, the clip length, any moved harm window, and a note on fit. The videos and the built packs stay on this machine and are gitignored, since the footage belongs to other people.

## Notes

- **Transcription:** faster-whisper `large-v3-turbo` by default. It uses the GPU only when the CUDA 12 libraries can load, otherwise the CPU. A GPU alone isn't enough, and trying it without those libraries can hang instead of failing.
- **No speech:** a video with no audio track gets frames and an empty transcript, marked `no audio track`.
- **Short moments:** every harm window gets at least one frame, but a 2-second window gets only one. CLIP-004's punch at 1:11 to 1:13 lands in `CLIP-004_t0072s.jpg` alone. An event shorter than 2 seconds could fall between frames, which is why the transcript and the reviewer's window are kept alongside the frames.

## The prompt I gave Claude

> build stage 02 in my youtube-moderation repo. lena's sheet (data/reviewer_labelled_clips.csv) has 12 clip_ids with durations and harm windows, and MUST_SHOW.md says what each video must show.
>
> fetching: for each row, find a video in the XD-Violence category listed in MUST_SHOW.md that shows what that row needs. before you download anything, show me the file name, source url, licence and size, and wait for my ok on each one. save to 02-evidence-packs/videos/ (gitignored) and add a row to sources.csv with clip_id, video, source_url, licence and trim_start, so the harmful moment lines up with lena's harm window. never fetch real footage of a child. CLIP-003 gets a stand-in with no kids in it, and the csv says it's a stand-in.
>
> the pack script: use ffmpeg to grab one frame every 2 clip seconds, named <clip_id>_t<seconds>s.jpg with 4-digit seconds. use faster-whisper with word timestamps. every time is in clip seconds, and source seconds = clip seconds + trim_start. each transcript line holds start, end, text, no_speech_prob, avg_logprob, likely_not_speech and in_harm_window. give each pack an audio label (speech, sparse, none, or no audio track). write packs/<clip_id>/ with frames/, pack.json and transcript.txt. refuse to save a pack if a frame is missing, a name disagrees with its time, or words are out of order. refuse a clip_id that isn't in lena's sheet, one listed twice, or a pack.json in the wrong folder. write pytest tests on a generated video, so the tests never download anything.
