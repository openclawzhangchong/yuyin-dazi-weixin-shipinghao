---
name: screenrecord-big-subtitle-video
description: "将录屏视频的原声提取为裁净首尾废话的 MP3，并据此制作 9:16 红色政务警示风大字字幕竖屏视频（顶部固定标题、下方持续推进的大字号字幕、六种进出特效、章节大卡、勾人封面与发布文案），默认针对 40–60 岁男性体制内受众与安卓机型优化，适用于视频号口播/讲解类内容。当用户发来屏幕录制、本地视频或视频分享链接，希望提取语音、去掉前后多余一两秒并做成大字字幕视频时使用。"
agent_created: true
---

# 录屏转大字字幕竖屏视频

## Overview

把录屏口播快速落成可直接发视频号的成品：**裁净首尾的 MP3 + 1080×1920 红色大字字幕 MP4 + 封面 PNG + 可离线播放 HTML + 发布文案**。视觉模板与 40 张背景已固定在 `assets/`，脚本负责音频裁切、字幕对齐、逐帧渲染，无需每次重写代码。

## Audience Preset（默认已启用：mature-male）

账号后台实测受众：**男 79.64%，40–49 岁 40.44%、50+ 30.80%（40+ 合计 71.24%），安卓 63.50%**；内容身份为纪检/廉政**纪律警示震慑而非科普**，语气「点名岗位＋别碰红线＋碰了留痕被查」，禁科普化与年轻化梗。模板据此做了如下固化，勿回退：

- 背景默认 `bg_31.jpg`（庄重深红系列 31–40），克制硬朗、无花卉碎金、压暗大留白；避免喜庆婚庆感与安卓压缩后糊屏的细碎纹理。
- 字幕按标点切为 **7–16 字短句**（合并上限 20 字），字号 **60–98px 粗体白字 + 深色描边**，每屏最多两行、每行 ≤ 9 字；底板深压不透明，金关键词 `#ffd166`。
- 6 种特效全保留但收敛幅度：飞入 ±480px/±1.8°、打字机 0.34s 内出完、弹入去模糊、擦除与中间展开保持利落，避免晃动和等待感。
- 账号规范可开关：`--brand-cover "智策Ai纪检利器"`（品牌字**仅封面**）、`--series-episode N`（片尾 4.5s「AI监督系列 第 N 期」角标）、`--simulation-note "模拟演示·非真实案例"`（模拟后台/数字时的水印）。非该系列视频不加这三个参数。

## Optional: 无录屏 / 无原声时做 TTS 配音
用户只给文字（无录屏原声）且要求配音时，用免费的 Edge-TTS（微软神经语音，**不消耗积分**）：
```bash
python "$SK/scripts/tts_build.py" --lines lines.txt --voice zh-CN-YunjianNeural \
  --rate +20% --gap 0.15 --cover-lead 0.35 \
  --out narration.mp3 --timeline-out timeline.json
```
`tts_build.py` 按句合成、去句首静音、无损 PCM 拼接，并同步输出与每句真实时长严格对齐的 `timeline.json`。**账号已选定默认音色 `zh-CN-YunjianNeural`（云健·激昂男声）**，最贴合纪律警示震慑定位与 40–60 岁男性受众；备选 `zh-CN-YunyangNeural` 沉稳男声/新闻、`zh-CN-YunxiNeural` 阳光男声、`zh-CN-XiaoxiaoNeural` 温暖女声。若纯静音无配音，用 `fast_render.py --no-audio`。

## Optional: 段落间自然停顿（≥10 段、每段停 1–1.5 秒）
用户要求「分成多段、段间停 1–1.5 秒更自然」时，在生成基础时间轴后加一步：
```bash
python "$SK/scripts/build_timeline.py" ... --paragraph-breaks-out input/breaks.txt
# 脚本按输入文案的每一行自动输出段落断点；如断点不在静音中，吸附到最近静音中点
python "$SK/scripts/add_pauses.py" --audio "output/<标题>-配音.mp3" \
  --timeline assets/timeline_base.json --breaks "$(cat input/breaks.txt)" --pause 1.2 \
  --out-audio "output/<标题>-配音-分段停顿.mp3" --out-timeline assets/timeline_paused.json
```
`add_pauses.py` 在 PCM 层无损插入停顿，同时把字幕时间整体后移，并让每段最后一条字幕**停留贯穿停顿**（不黑屏）；`build_timeline.py` 已禁止跨段落合并短句，避免提前露出下一段文字。

## Workflow

按下列顺序执行；详细参数、排错与合规要点见 `references/workflow.md`。

### 1. 提取并裁净音频
```bash
SK="<克隆后仓库目录，或安装到 ~/.workbuddy/skills/screenrecord-big-subtitle-video 的路径>"
python "$SK/scripts/audio_tools.py" extract --source <录屏.mp4> --out input/raw_audio.mp3
python "$SK/scripts/audio_tools.py" inspect --audio input/raw_audio.mp3
```
对 `raw_audio.mp3` 调用 `AudioTranscribe`，与用户原文比对，确定首尾废话的精确静音边界，再执行：
```bash
python "$SK/scripts/audio_tools.py" trim --audio input/raw_audio.mp3 \
  --start <S> --end <E> --out "output/<标题>-配音.mp3"
```
裁完再转写复核一次，并把这份已相对成品 MP3 的转写保存为 `input/asr.txt`。

### 2. 生成字幕时间轴
把用户原文修正错别字后按「一行一段」写入 `input/script.txt`，章节行写作 `一、xxx`（识别为整屏章节卡）；导出语音起始点：
```bash
python "$SK/scripts/audio_tools.py" inspect --audio "output/<标题>-配音.mp3" \
  --speech-starts input/trimmed_starts.txt
python "$SK/scripts/build_timeline.py" --asr input/asr.txt --script input/script.txt \
  --speech-starts input/trimmed_starts.txt --duration <MP3时长> --out assets/timeline.json
```
以字符级锚点对齐修正文案与 ASR（容忍同音错字、数字写法差异），按标点分句并吸附到真实起音，均匀轮换 6 种进出特效。

### 3. 组装 HTML 并渲染
```bash
python "$SK/scripts/build_html.py" --timeline assets/timeline.json \
  --out "output/<标题>-成片.html" \
  --title "<标题>" --title-main "<主标题>" --title-accent "<金色强调>" \
  --cover-line1 "<封面行1>" --cover-line2 "<封面金色大字>" --cover-line3 "<封面行3>" \
  --cover-sub "<勾人小字，支持 <br>>" --keywords "关键词1,关键词2,..." \
  --bg-index 31 [--brand-cover "智策Ai纪检利器"] [--series-episode N] [--simulation-note "..."]
python "$SK/scripts/fast_render.py" --html "output/<标题>-成片.html" \
  --audio "output/<标题>-配音.mp3" --duration <MP3时长> --out "output/<标题>-成片.mp4"
python "$SK/scripts/make_cover.py" --video "output/<标题>-成片.mp4" --out "output/<标题>-封面.png"
```
`--bg-index 1..40`：31–40 为默认庄重深红系列，01–30 为通用红色政务风，目录见 `assets/backgrounds/背景图目录.md`；换全新背景时用 ImageGen 生成 ≥3.7MP、9:16、**无文字无徽章无花卉碎金**的纯背景并传 `--bg`，生成后必拼总览目视排查乱码文字。

### 4. 验收与交付
`ffprobe` 核对 1080×1920 / 12fps / 时长；抽帧目视检查封面、章节卡、字幕断行与顶部固定标题；复核首尾转写干净、错别字已修正；另写 `发布文案.md`（结论前置、短句警示口吻、少 emoji，不科普化），用 `present_files` 交付 MP4、MP3、封面 PNG、HTML、文案。

## Visual Defaults
- 红底金字 9:16，默认 `bg_31.jpg`（庄重深红）；内置 40 张备用背景，`--bg-index 1..40`。总览：`背景图总览.jpg`、`庄重深红系列总览.jpg`。
- 顶部固定标题 + 章节胶囊；下方 60–98px 粗体白字 + 深描边，按标点智能断行、最多两行、关键词金色高亮，持续轻微上移，深压底板 + 金色进度条。
- 6 种特效：飞入、打字机、擦除、弹入、中间展开、反向飞入；3 张整屏章节卡。
- 底部固定「个人观点 · 仅供参考 · 无不良引导」。

## Compliance
**禁止在背景或封面加入国徽、党徽、国旗、印章及任何官方标志。**《中华人民共和国国徽法》限定国徽使用主体与场合，个人自媒体视频使用国徽属不当使用且易被平台判违规下架；党徽亦受《中国共产党党徽党旗条例》约束。仅使用纯装饰纹样（祥云、回纹、绸缎、华表线描、松竹暗纹等）。
封面标题用「家里有人准备考、刚进去的，先看完再决定」「点名岗位＋别碰红线」这类钩子，不使用「必须转发给XX」等诱导转发话术；不点名攻击具体单位或个人，不做绝对化承诺或收益暗示。

## Resources
- `scripts/audio_tools.py` — extract / inspect / trim，静音与首尾候选段探测
- `scripts/add_pauses.py` — 段落间插入 1–1.5 秒自然停顿并同步后移字幕
- `scripts/build_timeline.py` — 修正文案与 ASR 对齐、7–16 字短句分句、特效分配
- `scripts/build_html.py` — 由时间轴与配置生成独立离线 HTML（含受众与账号规范开关）
- `scripts/tts_build.py` — Edge-TTS 免费神经语音合成 + 逐句对齐时间轴
- `scripts/fast_render.py` — CDP JPEG 管道直推 ffmpeg，约 0.16s/帧
- `scripts/make_cover.py` — 从成片提取封面 PNG
- `assets/template.html`、`assets/red-bg.png`、`assets/red-bg-1080.jpg` — 固定模板与初代背景
- `assets/backgrounds/bg_01.jpg`..`bg_40.jpg`、两张总览图、`背景图目录.md` — 40 张备用背景库（31–40 为中年男性向）
- `references/workflow.md` — 完整分步说明、受众适配细则、验收清单
