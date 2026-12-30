#!/usr/bin/env python3
"""Assemble the standalone 9:16 animated HTML from a timeline JSON and config."""
import argparse
import base64
import json
import pathlib
import re

SKILL = pathlib.Path(__file__).resolve().parent.parent


def norm(s):
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", s or "")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--config", default=None, help="JSON file with config overrides")
    ap.add_argument("--template", default=str(SKILL / "assets/template.html"))
    ap.add_argument("--bg", default=None, help="Custom background image path")
    ap.add_argument("--bg-index", type=int, default=None,
                    help="Pick from the 40 built-in backgrounds (1-40); default 31 (庄重深红), see 背景图目录.md")
    ap.add_argument("--audience", choices=["mature-male", "general"], default="mature-male",
                    help="mature-male (default): 40-60yo male cadres, high contrast / large type / steady effects")
    ap.add_argument("--brand-cover", default=None, help="Brand text shown ONLY on the cover (e.g. 智策Ai纪检利器)")
    ap.add_argument("--series-episode", type=int, default=None,
                    help="Show tail badge 'AI监督系列 第 N 期' in the last 4.5s")
    ap.add_argument("--series-name", default="AI监督系列")
    ap.add_argument("--simulation-note", default=None,
                    help="Small watermark for simulated data/screens, e.g. 模拟演示·非真实案例")
    ap.add_argument("--out", required=True)
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--title", default=None)
    ap.add_argument("--title-main", default=None)
    ap.add_argument("--title-accent", default=None)
    ap.add_argument("--eyebrow", default=None)
    ap.add_argument("--cover-eyebrow", default=None)
    ap.add_argument("--cover-line1", default=None)
    ap.add_argument("--cover-line2", default=None)
    ap.add_argument("--cover-line3", default=None)
    ap.add_argument("--cover-sub", default=None)
    ap.add_argument("--cover-foot", default=None)
    ap.add_argument("--footer", default=None)
    ap.add_argument("--intro-label", default=None)
    ap.add_argument("--keywords", default=None, help="Comma-separated gold highlight terms")
    ap.add_argument("--cover-end", type=float, default=None)
    args = ap.parse_args()

    tl = json.loads(pathlib.Path(args.timeline).read_text(encoding="utf-8"))
    items = tl["items"]
    duration = args.duration or tl["duration"]

    cfg = {
        "duration": duration,
        "eyebrow": "实 话 实 说 · 干 货 分 享",
        "coverEyebrow": "实 话 实 说 · 干 货 分 享",
        "coverLine1": "",
        "coverLine2": "",
        "coverLine3": "",
        "coverSub": "",
        "coverFoot": "原 声 讲 解 · 大 字 字 幕",
        "flowTag": "— 原 声 字 幕 · 逐 句 跟 进 —",
        "footer": "个人观点 · 仅供参考 · 无不良引导",
        "introLabel": "开篇 · 先看清再决定",
        "keywords": [],
        "audience": args.audience,
        "brandCover": "", "seriesBadge": "", "simulationNote": "",
    }
    if args.brand_cover:
        cfg["brandCover"] = args.brand_cover
    if args.series_episode is not None:
        cfg["seriesBadge"] = "%s 第 %d 期" % (args.series_name, args.series_episode)
    if args.simulation_note:
        cfg["simulationNote"] = args.simulation_note
    if args.config:
        cfg.update(json.loads(pathlib.Path(args.config).read_text(encoding="utf-8")))
    overrides = {
        "eyebrow": args.eyebrow, "coverEyebrow": args.cover_eyebrow,
        "coverLine1": args.cover_line1, "coverLine2": args.cover_line2,
        "coverLine3": args.cover_line3, "coverSub": args.cover_sub,
        "coverFoot": args.cover_foot, "footer": args.footer,
        "introLabel": args.intro_label,
    }
    for k, v in overrides.items():
        if v is not None:
            cfg[k] = v
    if args.title_main:
        cfg["titleMain"] = args.title_main
    if args.title_accent:
        cfg["titleAccent"] = args.title_accent
    if args.keywords is not None:
        cfg["keywords"] = [x.strip() for x in args.keywords.split(",") if x.strip()]
    cfg.setdefault("titleMain", cfg["coverLine1"])
    cfg.setdefault("titleAccent", cfg["coverLine2"])

    # Determine cover end: cover stays through the spoken opening title
    first_sub = next((x for x in items if x["kind"] == "sub"), None)
    first_t = first_sub["t"] if first_sub else 1.95
    cover_end = args.cover_end if args.cover_end is not None else max(1.2, min(1.95, first_t))
    cfg["coverEnd"] = round(cover_end, 3)

    # If the opening spoken line is already the cover headline, hide its duplicate card
    cover_text = norm(cfg["coverLine1"] + cfg["coverLine2"] + cfg["coverLine3"] + cfg.get("titleMain", "") + cfg.get("titleAccent", ""))
    for it in items:
        if it["kind"] == "sub" and it["t"] < cover_end and cover_text:
            nt = norm(it["text"])
            if len(nt) >= 4 and (nt in cover_text or cover_text in nt):
                it["kind"] = "cover"
                cover_end = max(cover_end, min(2.4, it["t"] + it["dur"]))
                break
    # Any subtitle entirely inside the cover hold is carried by the cover itself
    for it in items:
        if it["kind"] == "sub" and it["t"] + it["dur"] <= cover_end + 0.05:
            it["kind"] = "cover"
    cfg["coverEnd"] = round(cover_end, 3)

    page_title = args.title or (cfg["coverLine1"] + cfg["coverLine2"]) or "大字字幕视频"
    cfg["duration"] = duration

    if args.bg_index is not None:
        bg_path = SKILL / ("assets/backgrounds/bg_%02d.jpg" % args.bg_index)
        if not bg_path.exists():
            raise ValueError("bg-index must be 1..40")
    else:
        bg_path = pathlib.Path(args.bg) if args.bg else (SKILL / "assets/backgrounds/bg_31.jpg")
    bg_b64 = base64.b64encode(bg_path.read_bytes()).decode("ascii")
    html = pathlib.Path(args.template).read_text(encoding="utf-8")
    html = html.replace("__PAGE_TITLE__", page_title)
    html = html.replace("__BG_B64__", bg_b64)
    html = html.replace("__CONFIG__", json.dumps(cfg, ensure_ascii=False, separators=(",", ":")))
    html = html.replace("__TIMELINE__", json.dumps(items, ensure_ascii=False, separators=(",", ":")))

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(json.dumps({"out": str(out), "items": len(items), "duration": duration,
                      "coverEnd": cfg["coverEnd"], "size": out.stat().st_size},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
