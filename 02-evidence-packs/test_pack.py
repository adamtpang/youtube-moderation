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

from pack import EvidencePack, Frame, Segment, Source, Word, build_pack, frame_name, load_pack, timecode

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
    assert [Path(f.file).name for f in full.frames][:2] == ["CLIP-999_t0000s.jpg", "CLIP-999_t0002s.jpg"]
    names = sorted(x.name for x in (tmp / "full/CLIP-999/frames").iterdir())
    assert names == [Path(f.file).name for f in full.frames]       # files on disk sort in time order
    assert all((tmp / "full/CLIP-999" / f.file).exists() for f in full.frames)
    assert full.frames[3].timecode == "0:06.0"


def test_words_carry_clip_second_times(built):
    _, full, _ = built
    words = [w.text.lower().strip(".,") for w in full.words]
    assert "breaking" in words and "news" in words
    first = next(w for w in full.words if w.text.lower().startswith("breaking"))
    assert SPEECH_AT - 0.6 <= first.start <= SPEECH_AT + 0.8     # spoken at 5s, heard at about 5s
    assert all(a.start <= b.start for a, b in zip(full.words, full.words[1:]))


def test_harm_window_is_marked_on_frames_words_and_lines(built):
    _, full, _ = built
    assert [f.t for f in full.frames_in_window()] == [4, 6, 8]
    assert any(w.in_harm_window for w in full.words)
    assert full.segments[0].in_harm_window          # the sentence spoken at 5s overlaps the 4-8s window


def test_every_time_in_a_line_is_in_clip_seconds(built):
    _, full, trimmed = built
    line = full.segments[0]
    assert set(line.model_dump()) == {"start", "end", "text", "no_speech_prob", "avg_logprob",
                                      "likely_not_speech", "in_harm_window"}
    assert 0 <= line.start < line.end <= full.duration
    assert trimmed.segments[0].start == pytest.approx(line.start - 3.0, abs=0.5)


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
    frames = [Frame(index=i, t=t, timecode=timecode(t), file=f"frames/{frame_name('CLIP-997', t)}")
              for i, t in enumerate([0, 2, 6])]                     # 4s is missing
    with pytest.raises(ValueError):
        EvidencePack(clip_id="CLIP-997", source=src, duration=6, frames=frames, words=[], segments=[])


def test_pack_refuses_words_out_of_order_or_past_the_end():
    src = Source(clip_id="CLIP-996", video="x.mp4")
    frames = [Frame(index=i, t=2 * i, timecode=timecode(2 * i), file=frame_name("CLIP-996", 2 * i)) for i in range(3)]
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


def test_one_short_sentence_counts_as_real_but_sparse_speech(built):
    _, full, _ = built
    assert full.audio == "sparse"          # 2.4 seconds of speech in a 13-second clip
    assert any(w.text.lower().startswith("breaking") for w in full.trusted_words())


def test_known_whisper_inventions_are_flagged():
    assert Segment(start=0, end=2, text="Thank you for watching!").likely_not_speech
    assert Segment(start=0, end=2, text="get him", no_speech_prob=0.9, avg_logprob=-1.4).likely_not_speech
    assert not Segment(start=0, end=2, text="Breaking news tonight", no_speech_prob=0.02, avg_logprob=-0.2).likely_not_speech


def test_music_only_clip_has_no_trusted_speech(tmp_path):
    """A clip with only a tone, standing in for a music bed: whatever Whisper hears isn't trusted speech."""
    if not shutil.which("ffmpeg"):
        pytest.skip("needs FFmpeg")
    video = tmp_path / "music.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=10:duration=8",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=8", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(video)], capture_output=True, check=True)
    p = build_pack(Source(clip_id="CLIP-995", video=str(video)), tmp_path, None, model_name="tiny")
    assert p.audio in ("none", "sparse") and len(p.frames) == 4


def test_silent_file_is_marked_no_audio_track(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("needs FFmpeg")
    video = tmp_path / "silent.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=10:duration=6",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)], capture_output=True, check=True)
    p = build_pack(Source(clip_id="CLIP-994", video=str(video)), tmp_path, None, model_name="tiny")
    assert p.audio == "no audio track" and p.words == [] and len(p.frames) == 3


def test_frame_names_say_the_clip_and_second():
    assert frame_name("CLIP-004", 0) == "CLIP-004_t0000s.jpg"
    assert frame_name("CLIP-004", 72) == "CLIP-004_t0072s.jpg"      # 1:12, inside the 1:11 to 1:13 window
    assert frame_name("CLIP-006", 412) == "CLIP-006_t0412s.jpg"


def test_a_frame_whose_name_disagrees_with_its_time_is_refused():
    src = Source(clip_id="CLIP-993", video="x.mp4")
    frames = [Frame(index=i, t=2 * i, timecode=timecode(2 * i), file=frame_name("CLIP-993", 2 * i)) for i in range(3)]
    frames[1] = frames[1].model_copy(update={"file": "frames/CLIP-993_t0009s.jpg"})
    with pytest.raises(ValueError):
        EvidencePack(clip_id="CLIP-993", source=src, duration=6, frames=frames, words=[], segments=[])


def test_sources_must_be_the_reviewers_clips_each_once():
    from build_packs import check_sources
    labelled = {f"CLIP-{i:03d}" for i in range(1, 13)}
    ok = [Source(clip_id="CLIP-001", video="a.mp4"), Source(clip_id="CLIP-012", video="b.mp4")]
    check_sources(ok, labelled)
    with pytest.raises(ValueError, match="not in the reviewer"):
        check_sources([Source(clip_id="CLIP-013", video="c.mp4")], labelled)
    with pytest.raises(ValueError, match="more than once"):
        check_sources([Source(clip_id="CLIP-004", video="a.mp4"), Source(clip_id="CLIP-004", video="b.mp4")], labelled)


def test_a_pack_in_the_wrong_folder_is_refused(built, tmp_path):
    tmp, _, _ = built
    wrong = tmp_path / "CLIP-004"
    wrong.mkdir()
    shutil.copy(tmp / "full/CLIP-999/pack.json", wrong / "pack.json")
    with pytest.raises(ValueError, match="its folder is CLIP-004"):
        load_pack(wrong / "pack.json")


def test_each_pack_folder_holds_frames_json_and_transcript(built):
    tmp, full, _ = built
    folder = tmp / "full/CLIP-999"
    assert sorted(x.name for x in folder.iterdir()) == ["frames", "pack.json", "transcript.txt"]
    assert all(x.name.startswith("CLIP-999_t") for x in (folder / "frames").iterdir())
