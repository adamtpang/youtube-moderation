"""Tests for the evidence pack builder.

The end-to-end test makes its own video, so nothing is downloaded: a 13-second FFmpeg test
pattern with a sentence spoken by the Windows built-in voice, starting 5 seconds in. It then
checks that frames land every 2 clip seconds, that words carry clip-second times, and that
trimming shifts the clock correctly.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pack import EvidencePack, Frame, Source, Word, build_pack, load_pack, timecode

SPEECH_AT = 5.0
SENTENCE = "Breaking news from the city centre tonight."


def make_video(tmp: Path) -> Path:
    if sys.platform != "win32" or not shutil.which("ffmpeg"):
        pytest.skip("needs Windows speech and FFmpeg to make the test video")
    speech = tmp / "speech.wav"
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          f"$s.SetOutputToWaveFile('{speech}'); $s.Speak('{SENTENCE}'); $s.Dispose()")
    if subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True).returncode != 0:
        pytest.skip("Windows speech is not available")
    video = tmp / "test.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=13",
                    "-i", str(speech), "-filter_complex",
                    f"[1:a]adelay={int(SPEECH_AT * 1000)}:all=1,apad=whole_dur=13[a]",
                    "-map", "0:v", "-map", "[a]", "-t", "13", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(video)], capture_output=True, check=True)
    return video


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("pack")
    video = make_video(tmp)
    full = build_pack(Source(clip_id="CLIP-999", video=str(video)), tmp / "full", (4.0, 8.0), model_name="tiny")
    trimmed = build_pack(Source(clip_id="CLIP-998", video=str(video), trim_start=3.0), tmp / "trim",
                         None, model_name="tiny")
    return tmp, full, trimmed


def test_a_frame_every_two_clip_seconds(built):
    tmp, full, _ = built
    assert [f.t for f in full.frames] == [0, 2, 4, 6, 8, 10, 12]
    assert all((tmp / "full/CLIP-999" / f.file).exists() for f in full.frames)
    assert full.frames[3].timecode == "0:06.0"


def test_words_carry_clip_second_times(built):
    _, full, _ = built
    words = [w.text.lower().strip(".,") for w in full.words]
    assert "breaking" in words and "news" in words
    first = next(w for w in full.words if w.text.lower().startswith("breaking"))
    assert SPEECH_AT - 0.6 <= first.start <= SPEECH_AT + 0.8     # spoken at 5s, heard at about 5s
    assert all(a.start <= b.start for a, b in zip(full.words, full.words[1:]))


def test_harm_window_is_marked_on_frames_and_words(built):
    _, full, _ = built
    assert [f.t for f in full.frames_in_window()] == [4, 6, 8]
    assert any(w.in_harm_window for w in full.words)


def test_trimming_moves_the_clock(built):
    _, full, trimmed = built
    assert trimmed.duration == pytest.approx(full.duration - 3.0, abs=0.1)
    a = next(w for w in full.words if w.text.lower().startswith("breaking")).start
    b = next(w for w in trimmed.words if w.text.lower().startswith("breaking")).start
    assert b == pytest.approx(a - 3.0, abs=0.5)                  # same word, 3 clip seconds earlier


def test_the_pack_round_trips_through_json(built):
    tmp, full, _ = built
    again = load_pack(tmp / "full/CLIP-999/pack.json")
    assert again == full and (tmp / "full/CLIP-999/transcript.txt").read_text(encoding="utf-8").strip()


def test_pack_refuses_a_missing_frame():
    src = Source(clip_id="CLIP-997", video="x.mp4")
    frames = [Frame(index=i, t=t, timecode=timecode(t), file=f"frames/f_{i + 1:05d}.jpg")
              for i, t in enumerate([0, 2, 6])]                     # 4s is missing
    with pytest.raises(ValueError):
        EvidencePack(clip_id="CLIP-997", source=src, duration=6, frames=frames, words=[], segments=[])


def test_pack_refuses_words_out_of_order_or_past_the_end():
    src = Source(clip_id="CLIP-996", video="x.mp4")
    frames = [Frame(index=i, t=2 * i, timecode=timecode(2 * i), file="f") for i in range(3)]
    with pytest.raises(ValueError):
        EvidencePack(clip_id="CLIP-996", source=src, duration=4, frames=frames, segments=[],
                     words=[Word(text="b", start=2, end=2.5, probability=1), Word(text="a", start=1, end=1.2, probability=1)])
    with pytest.raises(ValueError):
        EvidencePack(clip_id="CLIP-996", source=src, duration=4, frames=frames, segments=[],
                     words=[Word(text="late", start=3.9, end=6, probability=1)])


def test_frame_count_stops_before_the_end():
    from pack import frame_count
    assert (frame_count(13), frame_count(10), frame_count(10.04), frame_count(2)) == (7, 5, 6, 1)


def test_timecode_reads_like_a_timeline():
    assert timecode(100) == "1:40.0" and timecode(2.5) == "0:02.5"
