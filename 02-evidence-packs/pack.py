"""Turn one video into an evidence pack: a frame every 2 seconds and every spoken word with its time.

The clock: every time in a pack is in clip seconds. 0.0 is the first frame of the clip as it
was reviewed, the same clock as the reviewer's harm window (reviewer_harm_start_seconds and
reviewer_harm_end_seconds). If a source video is longer, `trim_start` says where the clip
begins in the source, and source_seconds = clip_seconds + trim_start. A later model that
cites "frame at 1:40" or "the word 'try' at 99.2s" can be checked against the real video.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

FRAME_EVERY = 2.0          # seconds between frames


def frame_name(clip_id: str, t: float) -> str:
    """The file name says which clip and which clip second it shows: CLIP-004_t0072s.jpg is
    CLIP-004 at 1:12. Seconds are zero-padded to 4 digits so the files sort in time order."""
    return f"{clip_id}_t{int(round(t)):04d}s.jpg"


def frame_count(duration: float) -> int:
    """Frames at 0, 2, 4... seconds while the clip is still running: a 13s clip has 7
    (0 to 12), a 10s clip has 5 (0 to 8), because nothing is on screen at exactly 10.0s."""
    return math.ceil(duration / FRAME_EVERY - 1e-9)
WORD_SLACK = 0.5           # Whisper can end a last word slightly past the end of the audio


def timecode(t: float) -> str:
    """Seconds to m:ss.s, the way a reviewer reads a timeline."""
    m, s = divmod(t, 60)
    return f"{int(m)}:{s:04.1f}"


class Source(BaseModel):
    clip_id: str = Field(pattern=r"^CLIP-\d{3}$")
    video: str                     # local file path (videos are never committed)
    source_url: str = ""
    licence: str = ""
    trim_start: float = Field(0.0, ge=0)
    duration: float | None = Field(None, gt=0)   # clip length in seconds; None = to the end
    stands_in_for: str = ""        # what this video stands in for, in plain words


class Frame(BaseModel):
    index: int = Field(ge=0)
    t: float = Field(ge=0)         # clip seconds
    timecode: str
    file: str                      # path inside the pack
    in_harm_window: bool = False


class Word(BaseModel):
    text: str
    start: float = Field(ge=0)     # clip seconds
    end: float = Field(ge=0)
    probability: float = Field(ge=0, le=1)
    in_harm_window: bool = False

    @model_validator(mode="after")
    def ordered(self):
        if self.end < self.start:
            raise ValueError(f"word '{self.text}' ends before it starts")
        return self


# Lines Whisper is known to invent over music, noise or silence.
HALLUCINATIONS = ("thank you for watching", "thanks for watching", "subscribe", "subtitles by",
                  "transcribed by", "please like", "see you next time", "amara.org")


class Segment(BaseModel):
    """One transcript line. Times are clip seconds, rounded to hundredths."""
    start: float = Field(ge=0)     # clip seconds
    end: float = Field(ge=0)       # clip seconds
    text: str
    no_speech_prob: float = 0.0    # Whisper's own estimate that this stretch isn't speech
    avg_logprob: float = 0.0       # how sure Whisper was of the words, closer to 0 is surer
    likely_not_speech: bool = False
    in_harm_window: bool = False   # the line overlaps the reviewer's harm window

    @model_validator(mode="after")
    def flag(self):
        # Whisper's own thresholds for "this probably wasn't speech", plus its usual inventions
        low = self.no_speech_prob > 0.6 and self.avg_logprob < -1.0
        invented = any(h in self.text.lower() for h in HALLUCINATIONS)
        self.likely_not_speech = self.likely_not_speech or low or invented
        return self


class EvidencePack(BaseModel):
    clip_id: str = Field(pattern=r"^CLIP-\d{3}$")
    source: Source
    duration: float = Field(gt=0)
    frame_every: float = FRAME_EVERY
    harm_window: tuple[float, float] | None = None   # the reviewer's window, clip seconds
    frames: list[Frame]
    words: list[Word]
    segments: list[Segment]
    language: str = ""
    transcriber: str = ""
    audio: str = "unknown"         # speech, sparse, none or no audio track

    def trusted_words(self) -> list[Word]:
        """Words from lines that look like real speech. A model citing the transcript should use these."""
        bad = [(s.start, s.end) for s in self.segments if s.likely_not_speech]
        return [w for w in self.words if not any(a - 0.05 <= w.start <= b + 0.05 for a, b in bad)]

    @model_validator(mode="after")
    def honest_clock(self):
        # one frame every 2 seconds from 0, none missing, none past the end
        expected = frame_count(self.duration)
        if len(self.frames) != expected:
            raise ValueError(f"expected {expected} frames for {self.duration:.1f}s, got {len(self.frames)}")
        for i, f in enumerate(self.frames):
            if f.index != i or abs(f.t - i * self.frame_every) > 1e-6:
                raise ValueError(f"frame {i} is at {f.t}s, not {i * self.frame_every}s")
            if not f.file.endswith(frame_name(self.clip_id, f.t)):
                raise ValueError(f"frame {i} is named {f.file}, which doesn't say {f.t:g}s")
        last = 0.0
        for w in self.words:
            if w.start + 1e-6 < last:
                raise ValueError(f"word '{w.text}' at {w.start}s is out of order")
            if w.end > self.duration + WORD_SLACK:
                raise ValueError(f"word '{w.text}' ends at {w.end}s, after the clip ends")
            last = w.start
        if self.harm_window:
            a, b = self.harm_window
            if not (0 <= a <= b <= self.duration):
                raise ValueError(f"harm window {a}-{b}s is outside the clip")
        return self

    def frames_in_window(self) -> list[Frame]:
        return [f for f in self.frames if f.in_harm_window]


# ---------- building ----------

def probe_duration(video: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(video)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def extract_frames(video: Path, out_dir: Path, trim_start: float, duration: float,
                   clip_id: str = "CLIP-000") -> list[tuple[int, float]]:
    """One JPEG every 2 clip seconds. Frame n shows what's on screen at clip second 2n, and is
    renamed to say so (see frame_name). Returns (index, clip_seconds) for each frame, read back
    from FFmpeg's own timestamps."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in list(out_dir.glob("f_*.jpg")) + list(out_dir.glob("*_t*s.jpg")):
        old.unlink()
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-ss", f"{trim_start:.3f}", "-i", str(video),
           "-t", f"{duration:.3f}", "-vf", f"fps=1/{FRAME_EVERY:g}:round=down:eof_action=pass,showinfo",
           "-q:v", "3", str(out_dir / "f_%05d.jpg")]
    run = subprocess.run(cmd, capture_output=True, text=True)
    if run.returncode != 0:
        raise RuntimeError(f"ffmpeg failed on {video}: {run.stderr[-400:]}")
    stamps = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", run.stderr)]
    files = sorted(out_dir.glob("f_*.jpg"))
    keep = frame_count(duration)
    # fps can report or write one extra frame at the very end; only the clip's own frames must exist
    if min(len(files), len(stamps)) < keep:
        raise RuntimeError(f"ffmpeg wrote {len(files)} frames ({len(stamps)} timestamps), the clip needs {keep}")
    for extra in files[keep:]:
        extra.unlink()
    out = []
    for i, (f, t) in enumerate(zip(files[:keep], stamps[:keep])):
        if abs(t - i * FRAME_EVERY) > 0.05:
            raise RuntimeError(f"frame {i} came out at {t}s, not {i * FRAME_EVERY}s")
        f.rename(out_dir / frame_name(clip_id, i * FRAME_EVERY))
        out.append((i, round(t, 3)))
    return out


def extract_audio(video: Path, wav: Path, trim_start: float, duration: float) -> bool:
    """16 kHz mono audio of the clip. Returns False when the video has no audio track."""
    has_audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                                "stream=index", "-of", "csv=p=0", str(video)],
                               capture_output=True, text=True).stdout.strip()
    if not has_audio:
        return False
    subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-ss", f"{trim_start:.3f}", "-i", str(video),
                    "-t", f"{duration:.3f}", "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                   capture_output=True, check=True)
    return True


_MODEL = {}


def _model(model_name: str, device: str):
    from faster_whisper import WhisperModel
    key = (model_name, device)
    if key not in _MODEL:
        _MODEL[key] = WhisperModel(model_name, device=device,
                                   compute_type="float16" if device == "cuda" else "int8")
    return _MODEL[key]


def cuda_usable() -> bool:
    """A GPU alone isn't enough: faster-whisper also needs the CUDA 12 cuBLAS library.
    If it can't load, trying the GPU can hang instead of failing, so check first."""
    import ctypes
    import sys as _sys
    try:
        import ctranslate2
        if not ctranslate2.get_cuda_device_count():
            return False
        ctypes.CDLL("cublas64_12.dll" if _sys.platform == "win32" else "libcublas.so.12")
        return True
    except Exception:
        return False


def transcribe(wav: Path, model_name: str, device: str = "auto"):
    """Every spoken word with its start and end, from faster-whisper.
    With device="auto" it uses the GPU only when the CUDA libraries can load, otherwise the CPU."""
    tries = ([("cuda" if cuda_usable() else "cpu")] + ["cpu"]) if device == "auto" else [device]
    tries = list(dict.fromkeys(tries))
    last_error = None
    for dev in tries:
        try:
            segments, info = _model(model_name, dev).transcribe(
                str(wav), word_timestamps=True, vad_filter=True, condition_on_previous_text=False)
            segs, words = [], []
            for s in segments:          # decoding happens here, so a missing CUDA library fails here
                segs.append(Segment(start=round(s.start, 2), end=round(s.end, 2), text=s.text.strip(),
                                    no_speech_prob=round(s.no_speech_prob, 3), avg_logprob=round(s.avg_logprob, 3)))
                for w in s.words or []:
                    words.append((w.word.strip(), round(w.start, 2), round(w.end, 2), round(w.probability, 3)))
            return segs, words, info.language
        except RuntimeError as e:
            last_error = e
            _MODEL.pop((model_name, dev), None)
    raise last_error


def build_pack(src: Source, out_root: Path, harm_window: tuple[float, float] | None,
               model_name: str = "large-v3-turbo", device: str = "auto") -> EvidencePack:
    video = Path(src.video)
    if not video.exists():
        raise FileNotFoundError(f"{src.clip_id}: video not found at {video}")
    length = probe_duration(video) - src.trim_start
    duration = round(min(src.duration or length, length), 3)
    pack_dir = out_root / src.clip_id
    stamps = extract_frames(video, pack_dir / "frames", src.trim_start, duration, src.clip_id)

    def inside(t0: float, t1: float | None = None) -> bool:
        if not harm_window:
            return False
        a, b = harm_window
        return (t1 if t1 is not None else t0) >= a and t0 <= b

    frames = [Frame(index=i, t=i * FRAME_EVERY, timecode=timecode(i * FRAME_EVERY),
                    file=f"frames/{frame_name(src.clip_id, i * FRAME_EVERY)}", in_harm_window=inside(i * FRAME_EVERY))
              for i, _ in stamps]
    wav = pack_dir / "audio.wav"
    segs, words, lang = [], [], ""
    audio_track = extract_audio(video, wav, src.trim_start, duration)
    if audio_track:
        segs, raw, lang = transcribe(wav, model_name, device)
        words = [Word(text=t, start=a, end=b, probability=p, in_harm_window=inside(a, b)) for t, a, b, p in raw]
        segs = [g.model_copy(update={"in_harm_window": inside(g.start, g.end)}) for g in segs]
        wav.unlink()
    has_audio = audio_track
    pack = EvidencePack(clip_id=src.clip_id, source=src, duration=duration, harm_window=harm_window,
                        frames=frames, words=words, segments=segs, language=lang,
                        transcriber=f"faster-whisper {model_name}", audio="unknown")
    pack.audio = audio_kind(pack, has_audio)
    (pack_dir / "pack.json").write_text(pack.model_dump_json(indent=1), encoding="utf-8")
    (pack_dir / "transcript.txt").write_text(
        "\n".join(f"[{timecode(s.start)} - {timecode(s.end)}] {s.text}" for s in segs) + "\n", encoding="utf-8")
    return pack


def audio_kind(pack: EvidencePack, has_audio: bool) -> str:
    """speech: real speech for at least a fifth of the clip. sparse: a few real words.
    none: an audio track, but nothing Whisper should be trusted on. no audio track: silent file."""
    if not has_audio:
        return "no audio track"
    spoken = sum(s.end - s.start for s in pack.segments if not s.likely_not_speech)
    if spoken >= 0.2 * pack.duration:
        return "speech"
    return "sparse" if pack.trusted_words() else "none"


def load_pack(path: Path) -> EvidencePack:
    """Load packs/<clip_id>/pack.json and check the folder and the pack agree on which clip it is."""
    path = Path(path)
    pack = EvidencePack.model_validate(json.loads(path.read_text(encoding="utf-8")))
    if path.parent.name != pack.clip_id:
        raise ValueError(f"{path} holds {pack.clip_id}, but its folder is {path.parent.name}")
    return pack
