#!/usr/bin/env python3
"""Build narration MP3 with Edge-TTS (free Microsoft neural voices) and an
exactly aligned subtitle timeline.

Usage:
  python tts_build.py --lines lines.txt --voice zh-CN-YunyangNeural \
      --rate +8% --gap 0.15 --cover-lead 0.35 \
      --out narration.mp3 --timeline-out timeline.json
"""
import argparse
import asyncio
import json
import pathlib
import subprocess
import tempfile

import edge_tts


def probe(path):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)], text=True).strip())


async def synth_all(lines, voice, rate, pitch, out_dir):
    paths = []
    for i, line in enumerate(lines, 1):
        p = out_dir / ("s%02d.mp3" % i)
        await edge_tts.Communicate(line, voice, rate=rate, pitch=pitch).save(str(p))
        paths.append(p)
    return paths


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--lines", required=True, help="UTF-8 text file, one sentence per line")
    ap.add_argument("--voice", default="zh-CN-YunjianNeural",
                    help="Default zh-CN-YunjianNeural(激昂男声，账号选定); "
                         "zh-CN-YunyangNeural(沉稳男声/新闻), zh-CN-YunxiNeural(阳光男声), "
                         "zh-CN-XiaoxiaoNeural(温暖女声)")
    ap.add_argument("--rate", default="+8%")
    ap.add_argument("--pitch", default="+0Hz")
    ap.add_argument("--gap", type=float, default=0.15, help="Pause between sentences")
    ap.add_argument("--cover-lead", type=float, default=0.35,
                    help="Lead-in silence before first sentence (cover transition)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeline-out", required=True)
    args = ap.parse_args()

    lines = [x.strip() for x in pathlib.Path(args.lines).read_text(encoding="utf-8").splitlines() if x.strip()]
    if not lines:
        raise ValueError("No lines found")
    with tempfile.TemporaryDirectory(prefix="wb-tts-") as td:
        tmp = pathlib.Path(td)
        paths = asyncio.run(synth_all(lines, args.voice, args.rate, args.pitch, tmp))
        # Trim leading silence of each clip, keep natural tail, convert to PCM wav
        wavs = []
        for i, p in enumerate(paths, 1):
            w = tmp / ("s%02d.wav" % i)
            subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(p), "-af", "silenceremove=start_periods=1:start_silence=0.02:start_threshold=-45dB",
                "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", str(w),
            ], check=True)
            wavs.append(w)
        # Build silence wavs and concat list
        def sil(dur, name):
            w = tmp / name
            subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "%.3f" % dur,
                "-c:a", "pcm_s16le", str(w),
            ], check=True)
            return w

        parts = [sil(args.cover_lead, "lead.wav")]
        items = [{"t": 0.0, "dur": round(args.cover_lead, 3),
                  "text": "封面", "kind": "cover", "effect": None}]
        t = args.cover_lead
        effects = ["flyLeft", "typewriter", "wipe", "pop", "flyRight", "splitReveal"]
        for i, w in enumerate(wavs):
            d = probe(w)
            items.append({"t": round(t, 3), "dur": round(d, 3), "text": lines[i],
                          "kind": "sub", "effect": effects[i % len(effects)]})
            parts.append(w)
            t += d
            if i < len(wavs) - 1:
                parts.append(sil(args.gap, "gap%02d.wav" % i))
                t += args.gap
        # Add tiny tail room
        tail = sil(0.35, "tail.wav")
        parts.append(tail)
        t += 0.35

        concat = tmp / "list.txt"
        concat.write_text("".join("file '%s'\n" % p.as_posix() for p in parts), encoding="utf-8")
        out = pathlib.Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat),
            "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", str(out),
        ], check=True)
        total = round(probe(out), 3)
        tl = {"duration": total, "items": items}
        tl_out = pathlib.Path(args.timeline_out)
        tl_out.parent.mkdir(parents=True, exist_ok=True)
        tl_out.write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"out": str(out), "timeline": str(tl_out), "voice": args.voice,
                          "duration": total, "sentences": len(lines)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
