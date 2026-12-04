"""Build an evidence pack for every clip listed in sources.csv.

    python build_packs.py                      # all clips in sources.csv
    python build_packs.py CLIP-007 CLIP-011    # just these
    python build_packs.py --model small        # a lighter Whisper model

sources.csv lists, per clip, the local video file that stands in for it, where it came from,
its licence, and where the clip starts in that video (trim_start). Packs are written to
packs/<clip_id>/: frames/ (a JPEG every 2 seconds), pack.json (every frame and word with its
clip-seconds time) and transcript.txt.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from must_show import harm_window, load_rows
from pack import Source, build_pack, timecode

HERE = Path(__file__).resolve().parent


def read_sources(path: Path) -> list[Source]:
    with path.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("video", "").strip()]
    return [Source(clip_id=r["clip_id"], video=str((path.parent / r["video"]).resolve())
                   if not Path(r["video"]).is_absolute() else r["video"],
                   source_url=r.get("source_url", ""), licence=r.get("licence", ""),
                   trim_start=float(r.get("trim_start") or 0),
                   duration=float(r["duration"]) if r.get("duration") else None,
                   stands_in_for=r.get("stands_in_for", "")) for r in rows]


def read_moved_windows(path: Path) -> dict[str, tuple[float, float]]:
    """Where a stand-in video's harmful moment really is, when it can't sit on the reviewer's clock.

    A picked video can be shorter than the reviewer's clip, or have its moment earlier than her
    window. Then sources.csv gives harm_start and harm_end in the pack's clip seconds, and the
    note column says why. Everywhere else the reviewer's window is used as is.
    """
    with path.open(encoding="utf-8") as f:
        return {r["clip_id"]: (float(r["harm_start"]), float(r["harm_end"]))
                for r in csv.DictReader(f) if r.get("harm_start") and r.get("harm_end")}


def check_sources(sources: list[Source], labelled: set[str]) -> None:
    """Keep the 12 packs separate: every pack is one of the reviewer's clip_ids, once."""
    ids = [s.clip_id for s in sources]
    unknown = sorted(set(ids) - labelled)
    if unknown:
        raise ValueError(f"not in the reviewer's sheet: {', '.join(unknown)}")
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise ValueError(f"listed more than once in sources.csv: {', '.join(dupes)}")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("clips", nargs="*")
    ap.add_argument("--sources", default=str(HERE / "sources.csv"))
    ap.add_argument("--out", default=str(HERE / "packs"))
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--device", default="auto")
    args = ap.parse_args(argv)

    labels = load_rows()
    sources = [s for s in read_sources(Path(args.sources)) if not args.clips or s.clip_id in args.clips]
    if not sources:
        print("no clips with a video in sources.csv yet")
        return 1
    check_sources(sources, set(labels))
    moved = read_moved_windows(Path(args.sources))
    for src in sources:
        window = moved.get(src.clip_id) or harm_window(labels[src.clip_id])
        pack = build_pack(src, Path(args.out), window, args.model, args.device)
        hits = pack.frames_in_window()
        print(f"{src.clip_id}: {len(pack.frames)} frames over {timecode(pack.duration)}, "
              f"{len(pack.words)} words, {len(hits)} frames in the harm window"
              + (f" ({hits[0].timecode} to {hits[-1].timecode})" if hits else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
