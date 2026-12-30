#!/usr/bin/env python3
"""Insert natural pauses between semantic paragraphs of a narration MP3 and
re-align the subtitle timeline (subtitles hold through each pause).

Usage:
  python add_pauses.py --audio narration.mp3 --timeline timeline.json \
      --breaks 11.6,26.4,... --pause 1.2 \
      --out-audio narration_paused.mp3 --out-timeline timeline_paused.json
"""
import argparse
import json
import pathlib
import subprocess
import tempfile


def probe(path):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)], text=True).strip())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--breaks", required=True,
                    help="Comma-separated paragraph break times in the ORIGINAL audio (seconds)")
    ap.add_argument("--pause", type=float, default=1.2,
                    help="Pause duration between paragraphs (recommended 1.0-1.5s)")
    ap.add_argument("--out-audio", required=True)
    ap.add_argument("--out-timeline", required=True)
    args = ap.parse_args()

    tl = json.loads(pathlib.Path(args.timeline).read_text(encoding="utf-8"))
    items = tl["items"]
    breaks = sorted(set(float(x) for x in args.breaks.split(",") if x.strip()))
    total = probe(args.audio)

    with tempfile.TemporaryDirectory(prefix="wb-pause-") as td:
        tmp = pathlib.Path(td)
        boundaries = [0.0] + breaks + [total]
        parts = []
        for i in range(len(boundaries) - 1):
            s, e = boundaries[i], boundaries[i + 1]
            w = tmp / ("p%02d.wav" % i)
            subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", "%.3f" % s, "-to", "%.3f" % e, "-i", args.audio,
                "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", str(w),
            ], check=True)
            parts.append(w)
            if i < len(boundaries) - 2:
                sil = tmp / ("sil%02d.wav" % i)
                subprocess.run([
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                    "-t", "%.3f" % args.pause, "-c:a", "pcm_s16le", str(sil),
                ], check=True)
                parts.append(sil)
        concat = tmp / "list.txt"
        concat.write_text("".join("file '%s'\n" % p.as_posix() for p in parts), encoding="utf-8")
        out_audio = pathlib.Path(args.out_audio)
        out_audio.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat),
            "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", str(out_audio),
        ], check=True)

    # Shift timeline times by cumulative pauses before each item;
    # extend the subtitle spanning each break so it stays visible during the pause.
    shifted = []
    for it in items:
        offset = sum(args.pause for b in breaks if b <= it["t"])
        shifted.append(dict(it, t=round(it["t"] + offset, 3),
                            dur=round(it["dur"], 3)))
    for b in breaks:
        # choose the last non-chapter subtitle starting before the break
        cand = [x for x in shifted if x["t"] <= b + 0.02 and x["kind"] == "sub"]
        if cand:
            cand[-1]["dur"] = round(cand[-1]["dur"] + args.pause, 3)

    # Fix any overlap created by extension (should not happen with clean breaks)
    for i in range(len(shifted) - 1):
        if shifted[i]["t"] + shifted[i]["dur"] > shifted[i + 1]["t"]:
            shifted[i]["dur"] = round(shifted[i + 1]["t"] - shifted[i]["t"], 3)

    new_total = round(probe(out_audio), 3)
    tl_out = pathlib.Path(args.out_timeline)
    tl_out.parent.mkdir(parents=True, exist_ok=True)
    tl_out.write_text(json.dumps({"duration": new_total, "items": shifted},
                                 ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out_audio": str(out_audio), "out_timeline": str(tl_out),
                      "paragraphs": len(breaks) + 1, "pause": args.pause,
                      "duration": new_total}, ensure_ascii=False))


if __name__ == "__main__":
    main()
