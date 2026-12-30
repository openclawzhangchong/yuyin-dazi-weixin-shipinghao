#!/usr/bin/env python3
"""Extract, inspect and trim narration audio from a screen recording.

Subcommands:
  extract  --source VIDEO --out RAW_MP3
  inspect  --audio MP3
  trim     --audio MP3 --start S --end E --out OUT_MP3
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def probe_duration(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)])
    return float(r.stdout.strip())


def silences(path, thresh="-38dB", min_dur="0.12"):
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af",
         "silencedetect=noise=%s:d=%s" % (thresh, min_dur), "-f", "null", "-"],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace")
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", r.stderr)]
    ends = [(float(s), float(e)) for s, e in
            re.findall(r"silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)", r.stderr)]
    if len(starts) > len(ends):
        starts = starts[-len(ends):]
    elif len(ends) > len(starts):
        ends = ends[:len(starts)]
    pairs = [(round(s, 3), round(e, 3), round(d, 3))
             for (s, (e, d)) in zip(starts, ends)]
    return pairs


def inspect(audio):
    dur = probe_duration(audio)
    sil = silences(audio)
    speech_starts = [e for _, e, _ in sil]
    if sil and sil[0][0] > 0.15:
        speech_starts.insert(0, 0.0)
    head = [p for p in sil if p[0] < 6.0 and p[2] >= 0.30]
    tail = [p for p in sil if p[0] > dur - 6.0 and p[2] >= 0.30]
    return {
        "audio": str(audio), "duration": round(dur, 3),
        "first_speech": speech_starts[0] if speech_starts else 0.0,
        "last_silence_start": sil[-1][0] if sil else dur,
        "head_gaps_ge_0.30s": head,
        "tail_gaps_ge_0.30s": tail,
        "silences": sil,
        "speech_starts": speech_starts,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("extract")
    p.add_argument("--source", required=True)
    p.add_argument("--out", required=True)

    p = sub.add_parser("inspect")
    p.add_argument("--audio", required=True)
    p.add_argument("--speech-starts-out", default=None)

    p = sub.add_parser("trim")
    p.add_argument("--audio", required=True)
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--end", type=float, default=None)
    p.add_argument("--out", required=True)

    args = ap.parse_args()
    if args.cmd == "extract":
        out = pathlib.Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", args.source, "-vn", "-acodec", "libmp3lame", "-b:a", "192k",
            "-ac", "1", "-ar", "44100", str(out),
        ], check=True)
        info = inspect(out)
        print(json.dumps({k: v for k, v in info.items() if k not in ("silences", "speech_starts")},
                         ensure_ascii=False, indent=2))
    elif args.cmd == "inspect":
        info = inspect(args.audio)
        if args.speech_starts_out:
            pathlib.Path(args.speech_starts_out).write_text(
                "\n".join("%.3f" % x for x in info["speech_starts"]) + "\n", encoding="utf-8")
        print(json.dumps({k: v for k, v in info.items() if k not in ("silences", "speech_starts")},
                         ensure_ascii=False, indent=2))
    elif args.cmd == "trim":
        dur = probe_duration(args.audio)
        end = args.end if args.end is not None else dur
        span = end - args.start
        out = pathlib.Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", "%.3f" % args.start, "-to", "%.3f" % end, "-i", args.audio,
            "-af", "afade=t=in:st=0:d=0.02,afade=t=out:st=%.3f:d=0.02" % max(0.0, span - 0.02),
            "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "192k", str(out),
        ], check=True)
        print(json.dumps({"out": str(out), "start": args.start, "end": end,
                          "duration": round(probe_duration(out), 3)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
