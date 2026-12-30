#!/usr/bin/env python3
"""Extract the cover frame from the rendered MP4 (while the cover is held)."""
import argparse
import pathlib
import subprocess


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--at", type=float, default=0.5,
                    help="Timestamp inside the cover hold window (default 0.5s)")
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", "%.3f" % args.at, "-i", args.video, "-frames:v", "1", str(out),
    ], check=True)
    print("cover:", out)


if __name__ == "__main__":
    main()
