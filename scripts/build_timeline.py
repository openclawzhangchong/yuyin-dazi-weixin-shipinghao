#!/usr/bin/env python3
"""Align a corrected script to ASR segment timestamps and emit an animated
subtitle timeline JSON.

Usage:
  python build_timeline.py --asr asr.json --script script.txt \
      [--speech-starts starts.txt] [--duration 195.24] --out timeline.json

ASR input accepts either a JSON list of {"start":..,"end":..,"text":..} or
AudioTranscribe's raw "[0:0.000,0:3.550,0]  text" lines.

Script format: one paragraph per line; blank lines ignored. Lines beginning
with "一、".."十、" or "# " become full-screen chapter cards.
"""
import argparse
import bisect
import difflib
import json
import pathlib
import re

PUNCT = set("，。？！：；、,.!?:;\"'“”‘’（）()【】[]·—- \t")
EFFECTS = ["flyLeft", "typewriter", "wipe", "pop", "flyRight", "splitReveal"]
BIGRAMS = set((
    "部门 单位 机关 案件 线索 问题 材料 审理 调查 监督 管理 工作 人员 同志 领导 干部 "
    "纪律 检查 知道 觉得 应该 可以 到底 什么 怎么 这个 那个 我们 他们 自己 今天 时候 地方 事情 "
    "数据 分析 汇总 报告 制度 规定 程序 质量 台账 报表 专项 整治 情况 原因 压力 强度 核心 主力 "
    "证据 定性 处理 手续 办理 留置 谈话 外围 熬夜 清单 退回 补正 资金 走向 专业 依据 "
    "中枢 神经 安全 红线 文书 编号 日常 运转 交叉 比对 准确 喝水 真正 适合 扛住 反对 催报 "
    "某个 每个 各个 一个 三个 几个 三五 这种 那种 这些 那些 有的 没有 不是 就是 反映 举报 "
    "事实 传言 猜测 情绪 印象 诉求 明确 合理 保密 隐私 核实 管辖 范围 时间 地点 经过 具体 "
    "签字 转账 凭证 聊天 记录 合同 票据 照片 视频 会议 采购 补贴 人事 安排 收礼 吃喝 行为"
).split())
CHAPTER_RE = re.compile(r"^\s*(?:[一二三四五六七八九十]+、|第[一二三四五六七八九十]+[部分章节]\s*[：:、]?|#\s*)")


def norm(s):
    return "".join(ch for ch in s if ch not in PUNCT)


def weight(text):
    total = 0.0
    for ch in text:
        if ch in PUNCT:
            total += 0.25
        elif ch.isascii() and ch.isalnum():
            total += 0.55
        else:
            total += 1.0
    return max(0.5, total)


def parse_asr(path):
    raw = pathlib.Path(path).read_text(encoding="utf-8").strip()
    if raw.startswith("["):
        try:
            data = json.loads(raw)
            if isinstance(data, list) and data and "start" in data[0]:
                return data
        except json.JSONDecodeError:
            pass
    segs = []
    for line in raw.splitlines():
        m = re.match(r"\[(\d+):([0-9.]+),(\d+):([0-9.]+),\d+\]\s*(.*)", line.strip())
        if m:
            s = int(m.group(1)) * 60 + float(m.group(2))
            e = int(m.group(3)) * 60 + float(m.group(4))
            segs.append({"start": s, "end": e, "text": m.group(5).strip()})
    if not segs:
        raise ValueError("Could not parse ASR segments")
    return segs


def build_char_timeline(segs):
    chars, times = [], []
    for seg in segs:
        t0, t1 = float(seg["start"]), float(seg["end"])
        n = len(norm(seg["text"]))
        if n == 0:
            continue
        for i in range(n):
            chars.append(norm(seg["text"])[i])
            times.append(t0 + (t1 - t0) * (i + 0.5) / n)
    return "".join(chars), times


def chunk_paragraph(paragraph, min_len=7, max_len=16):
    """Split into readable chunks at clause boundaries, never mid-sentence."""
    text = paragraph.strip()
    if not text:
        return []
    if len(text) <= max_len:
        return [text]
    # 1. Split into sentences at strong punctuation
    sentences, cur = [], ""
    for ch in text:
        cur += ch
        if ch in "。！？；":
            sentences.append(cur)
            cur = ""
    if cur:
        sentences.append(cur)
    # 2. Split long sentences into comma-delimited clauses
    clauses = []
    for s in sentences:
        parts, buf = [], ""
        for ch in s:
            buf += ch
            if ch in "，、：":
                parts.append(buf)
                buf = ""
        if buf:
            parts.append(buf)
        clauses.append(parts)
    # 3. Greedily pack clauses up to max_len
    chunks = []
    for parts in clauses:
        cur = ""
        for p in parts:
            if len(p) > max_len:
                if cur:
                    chunks.append(cur)
                    cur = ""
                remain = p
                while len(remain) > max_len:
                    cut = max_len
                    # Avoid splitting a common 2-char word across chunks
                    if cut < len(remain) and remain[cut - 1:cut + 1] in BIGRAMS:
                        cut -= 1
                    elif cut < len(remain) and remain[cut:cut + 2] in BIGRAMS:
                        cut += 1
                    chunks.append(remain[:cut])
                    remain = remain[cut:]
                if remain:
                    chunks.append(remain)
                continue
            if cur and len(cur) + len(p) > max_len:
                chunks.append(cur)
                cur = p
            else:
                cur += p
        if cur:
            chunks.append(cur)
    # 4. Absorb tiny tails into the previous chunk when reasonable
    merged = []
    for c in chunks:
        if merged and (len(c) < min_len or len(merged[-1]) + len(c) <= max_len + 2):
            if len(merged[-1]) + len(c) <= max_len + 4:
                merged[-1] += c
                continue
        merged.append(c)
    return merged


def parse_script(path, min_len=8, max_len=22):
    items = []
    for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        if CHAPTER_RE.match(line):
            clean = re.sub(r"^#\s*", "", line).strip()
            items.append({"text": clean, "kind": "chapter", "_para_end": True})
        else:
            chunks = chunk_paragraph(line, min_len, max_len)
            for j, c in enumerate(chunks):
                items.append({"text": c, "kind": "sub",
                              "_para_end": (j == len(chunks) - 1)})
    return items


def map_positions(script_norm, asr_norm, asr_times):
    """Return a function mapping script char index -> ASR timestamp."""
    sm = difflib.SequenceMatcher(None, script_norm, asr_norm, autojunk=False)
    anchors = []
    for a, b, size in sm.get_matching_blocks():
        if size >= 2:
            for k in range(size):
                anchors.append((a + k, b + k))
    anchors.sort()
    # Deduplicate / keep monotonic anchors
    mono = []
    for a, b in anchors:
        if not mono or (a > mono[-1][0] and b > mono[-1][1]):
            mono.append((a, b))
    a_idx = [x[0] for x in mono]
    b_idx = [x[1] for x in mono]
    total_a = max(1, len(script_norm))
    total_b = max(1, len(asr_norm))

    def ts(pos):
        pos = max(0, min(total_a, pos))
        j = bisect.bisect_right(a_idx, pos) - 1
        if j >= 0 and j + 1 < len(mono):
            a0, b0 = mono[j]
            a1, b1 = mono[j + 1]
            ratio = (pos - a0) / max(1, a1 - a0)
            bpos = b0 + ratio * (b1 - b0)
        elif j >= 0:
            a0, b0 = mono[j]
            bpos = b0 + (pos - a0)
        elif mono:
            a0, b0 = mono[0]
            bpos = b0 - (a0 - pos)
        else:
            bpos = pos / total_a * total_b
        bpos = max(0, min(total_b - 1, bpos))
        i = int(bpos)
        frac = bpos - i
        return asr_times[i] * (1 - frac) + asr_times[min(len(asr_times) - 1, i + 1)] * frac

    return ts, len(mono)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--asr", required=True)
    ap.add_argument("--script", required=True)
    ap.add_argument("--speech-starts", default=None)
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--paragraph-breaks-out", default=None,
                    help="Write comma-separated paragraph break timestamps (one per input line)")
    ap.add_argument("--min-chunk", type=int, default=7,
                    help="Shortest subtitle chunk (default 7 for 40-60yo viewers)")
    ap.add_argument("--max-chunk", type=int, default=16,
                    help="Longest subtitle chunk (default 16 for 40-60yo viewers)")
    ap.add_argument("--chapter-dur", type=float, default=2.0)
    ap.add_argument("--snap", type=float, default=0.30)
    args = ap.parse_args()

    segs = parse_asr(args.asr)
    duration = args.duration or max(float(s["end"]) for s in segs)
    asr_norm, asr_times = build_char_timeline(segs)
    items = parse_script(args.script, args.min_chunk, args.max_chunk)

    # Build normalized script string and char -> item index map
    script_norm, char_item = [], []
    for idx, it in enumerate(items):
        it["_c0"] = len(script_norm)
        for ch in norm(it["text"]):
            script_norm.append(ch)
            char_item.append(idx)
        it["_c1"] = len(script_norm)
    script_norm = "".join(script_norm)
    ts, anchor_count = map_positions(script_norm, asr_norm, asr_times)

    speech_starts = []
    if args.speech_starts and pathlib.Path(args.speech_starts).exists():
        speech_starts = [float(x) for x in
                         pathlib.Path(args.speech_starts).read_text().split()]

    for it in items:
        it["t"] = round(max(0.0, ts(it["_c0"])), 3)

    # Snap boundaries to nearby speech onsets
    for it in items[1:]:
        best, best_d = it["t"], args.snap
        for s in speech_starts:
            cand = s - 0.05
            if abs(cand - it["t"]) < best_d:
                best_d, best = abs(cand - it["t"]), cand
        it["t"] = round(best, 3)

    # Enforce monotonic starts
    min_step = 0.45
    for i in range(1, len(items)):
        if items[i]["t"] < items[i - 1]["t"] + min_step:
            items[i]["t"] = round(min(duration - min_step, items[i - 1]["t"] + min_step), 3)

    # Compute durations
    for i, it in enumerate(items):
        if it["kind"] == "chapter":
            it["dur"] = round(min(args.chapter_dur, duration - it["t"]), 3)
        else:
            nxt = items[i + 1]["t"] if i + 1 < len(items) else duration
            it["dur"] = round(max(0.5, nxt - it["t"]), 3)
        it["effect"] = "chapter" if it["kind"] == "chapter" else None

    # Merge tiny subtitle chunks
    merged = []
    for it in items:
        if (it["kind"] == "sub" and it["dur"] < 1.05 and merged
                and merged[-1]["kind"] == "sub"
                and not merged[-1].get("_para_end")
                and len(merged[-1]["text"]) + len(it["text"]) <= 20):
            prev = merged[-1]
            prev["text"] += it["text"]
            prev["dur"] = round(it["t"] + it["dur"] - prev["t"], 3)
        else:
            merged.append(it)
    i = 0
    while i < len(merged) - 1:
        if (merged[i]["kind"] == "sub" and merged[i]["dur"] < 1.05
                and merged[i + 1]["kind"] == "sub"
                and not merged[i].get("_para_end")
                and len(merged[i]["text"]) + len(merged[i + 1]["text"]) <= 20):
            merged[i]["text"] += merged[i + 1]["text"]
            merged[i]["dur"] = round(merged[i + 1]["t"] + merged[i + 1]["dur"] - merged[i]["t"], 3)
            merged.pop(i + 1)
        else:
            i += 1
    items = merged

    # Evenly distribute 6 entrance/exit effects, no adjacent repeats
    k, last = 0, None
    for it in items:
        if it["kind"] != "sub":
            continue
        eff = EFFECTS[k % len(EFFECTS)]
        k += 1
        if eff == last:
            eff = EFFECTS[k % len(EFFECTS)]
            k += 1
        it["effect"] = eff
        last = eff

    if args.paragraph_breaks_out:
        # Paragraph break sits in the silence after the last char of each line
        bps = [round(min(duration, ts(it["_c1"]) + 0.08), 3)
               for it in items if it.get("_para_end")][:-1]
        pathlib.Path(args.paragraph_breaks_out).write_text(
            ",".join("%.3f" % b for b in bps), encoding="utf-8")

    for it in items:
        it.pop("_c0", None)
        it.pop("_c1", None)
        it.pop("_para_end", None)
    items[-1]["dur"] = round(max(0.5, duration - items[-1]["t"]), 3)

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"duration": duration, "items": items},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(out), "items": len(items),
                      "chapters": sum(1 for x in items if x["kind"] == "chapter"),
                      "anchors": anchor_count, "duration": duration},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
