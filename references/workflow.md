# 录屏 → 大字字幕竖屏视频：完整工作流

## 适用场景
用户发来一段录屏（mp4 / 本地路径 / 分享链接），通常同时给出逐字文案，要求：
1. 提取原声并裁掉开头/结尾一两秒无用的试音、静音或杂音，交付完整 MP3；
2. 用该 MP3 做一期 9:16 竖屏视频（发视频号）：红色背景、顶部固定标题、下方大字幕持续推进、字幕进出带多种特效、有勾人的封面。

## 环境依赖
- `ffmpeg` / `ffprobe`（PATH 中）
- Python 3 + `websocket-client`
- Edge 或 Chrome（无头截图用，默认 `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`）
- 音频转写：调用延迟工具 `AudioTranscribe`（传入本地音频路径，返回 `[0:0.000,0:3.550,0] 文本` 格式的带时间戳转写）

## 无原声时的 TTS 配音分支
用户只给文字、要求配音时，跳过第 1–2 步，用 `scripts/tts_build.py`（Edge-TTS 免费神经语音，不耗积分）：
```bash
python "$SK/scripts/tts_build.py" --lines lines.txt --voice zh-CN-YunjianNeural \
  --rate +20% --gap 0.15 --cover-lead 0.35 \
  --out narration.mp3 --timeline-out timeline.json
```
**账号已选定默认音色 `zh-CN-YunjianNeural`（云健·激昂男声）**，警示震慑感最强、更贴合 40–60 岁男性体制内受众；备选 `zh-CN-YunyangNeural`（沉稳男声·新闻）、`zh-CN-YunxiNeural`（阳光男声）、`zh-CN-XiaoxiaoNeural`（温暖女声）。短句可先用 `+20%` 语速卡 10 秒，长文案可降回 `+5%`~`+8%`。脚本输出与每句真实时长对齐的 timeline，直接进第 6 步；若要求纯静音，渲染时用 `fast_render.py --no-audio`。

## 分步执行

### 0. 建目录 / 下载素材
在当前工作区建 `input/`、`output/`、`assets/`。若为 URL，用 `curl -L -o input/recording.mp4 "<url>"` 下载。

### 1. 提取原始音频 + 探测静音
```bash
SK="<克隆后仓库目录，或安装到 ~/.workbuddy/skills/screenrecord-big-subtitle-video 的路径>"
python "$SK/scripts/audio_tools.py" extract --source input/recording.mp4 --out input/raw_audio.mp3
python "$SK/scripts/audio_tools.py" inspect --audio input/raw_audio.mp3
```
`inspect` 输出 `head_gaps_ge_0.30s`、`tail_gaps_ge_0.30s` 和全部静音段，用来定位候选裁剪点。

### 2. 用转写判定首尾废话（关键，不要只按静音裁）
对 `input/raw_audio.mp3` 调用 `AudioTranscribe`，把转写首句、末句与用户提供的原文比对：
- 录屏常见开头废话：试音词、口头禅、设备提示音 + 一段静音；
- 常见结尾废话：录制结束提示、编辑软件语音、结尾咂嘴/点击声。
取「第一句真正文案起音前最近的一段静音终点」为 `--start`，「最后一句真正文案收音后最近的一段静音起点」为 `--end`。
> 例：开头 0.21–0.95s 是「和北方口语」，0.95–1.66s 静音，1.66s 起为「纪委监委哪个部门最好？」 → `--start 1.62`；结尾最后一句在 196.82s 收音，197.31s 起是杂音 → `--end 196.86`。

### 3. 裁切并交付干净 MP3
```bash
python "$SK/scripts/audio_tools.py" trim --audio input/raw_audio.mp3 \
  --start 1.62 --end 196.86 --out "output/<标题>-配音.mp3"
```
再对成品 MP3 调用一次 `AudioTranscribe` 复核首尾无废话、无截断，并**直接保存这份带时间戳的转写**作为下一步 ASR 输入（时间戳已相对成品 MP3，省去换算）。

### 4. 准备 `script.txt` 与 `asr.txt`
- `asr.txt`：上一步转写原文原样保存（支持 `[0:0.000,0:3.550,0] ...` 行格式，也支持 JSON 数组）。
- `script.txt`：用户原文，**修正错别字**（用户常故意埋错字，如「数据分西汇总表」→「数据分析汇总表」），一行一段；章节行写成 `一、纪检监察室`、`二、案件审理室`（可用 `# ` 开头，脚本会自动识别为整屏章节卡）。
- 同时导出语音起始点用于边界吸附：
```bash
python "$SK/scripts/audio_tools.py" inspect --audio "output/<标题>-配音.mp3" \
  --speech-starts input/trimmed_starts.txt
```

### 5. 生成字幕时间轴
```bash
python "$SK/scripts/build_timeline.py" --asr input/asr.txt --script input/script.txt \
  --speech-starts input/trimmed_starts.txt --duration <MP3时长> --out assets/timeline.json
```
脚本用 `difflib.SequenceMatcher` 在「修正后文案」和「ASR 文本」之间做字符级锚点对齐，能容忍同音错字与数字写法差异（如「三五个人」vs「35个人」），再按标点分句并把切点吸附到真实语音起音，最后均匀分配 6 种进出特效（飞入 / 打字机 / 擦除 / 弹入 / 中间展开 / 反向飞入），并合并过短字幕。
检查输出：`chapters` 时间是否与原声章节起音吻合，`maxlen` ≤ 20（默认分句上限 16 字），`min dur` ≥ 1.0。

### 5b. 段落间自然停顿（按需）
用户要求把内容分成至少 10 段、段间停 1–1.5 秒时：
- `script.txt` 按语义一行一段（20 行即 20 段），`build_timeline.py` 加 `--paragraph-breaks-out input/breaks.txt` 自动输出段落断点；
- 用 `silencedetect` 校验每个断点是否落在静音里，不在则吸附到最近静音中点；
- 运行 `add_pauses.py --pause 1.2`，在 PCM 层无损插停顿、整体后移字幕，并让每段最后一条字幕停留贯穿停顿（不黑屏）；
- 用输出的 `timeline_paused.json` 与 `配音-分段停顿.mp3` 进入第 6、7 步。

### 6. 组装 HTML（封面 + 标题 + 配色 + 关键词）
```bash
python "$SK/scripts/build_html.py" --timeline assets/timeline.json \
  --out "output/<标题>-成片.html" \
  --title "<视频号标题>" --title-main "<主标题>" --title-accent "<金色强调标题>" \
  --cover-line1 "<封面第一行>" --cover-line2 "<封面金色大字>" --cover-line3 "<封面副标>" \
  --cover-sub "<封面勾人小字，可用 <br> 换行>" \
  --keywords "关键词1,关键词2,..." --bg-index 31 \
  [--brand-cover "智策Ai纪检利器"] [--series-episode N] [--simulation-note "模拟演示·非真实案例"] \
  [--config config.json]
```
内置 **40 张备用红色背景**（`assets/backgrounds/bg_01.jpg`..`bg_40.jpg`），默认 `--bg-index 31`。**31–40 为「庄重深红」中年男性向专属系列**（总览 `庄重深红系列总览.jpg`）：无牡丹卷草角花碎金、压暗硬朗、大留白，最贴合纪律警示定位；01–30 为通用红色政务风（总览 `背景图总览.jpg`），慎用 09 牡丹、13 金箔、15 卷草、07 星点。若需全新背景，用 ImageGen 生成 9:16 且像素 ≥ 3,686,400（如 1440×2560）、**无文字无徽章无人物无花卉碎金**的纯背景，再传 `--bg`；生成后必须拼总览目视排查是否混入乱码文字或标志。

账号规范开关（仅该账号系列视频使用）：`--brand-cover` 品牌字**只出现在封面**；`--series-episode N` 在片尾 4.5s 显示「AI监督系列 第 N 期」大字角标；`--simulation-note` 在出现模拟数字/后台画面时显示「模拟演示·非真实案例」水印。

### 7. 渲染 MP4 + 导出封面
```bash
python "$SK/scripts/fast_render.py" --html "output/<标题>-成片.html" \
  --audio "output/<标题>-配音.mp3" --duration <MP3时长> --out "output/<标题>-成片.mp4"
python "$SK/scripts/make_cover.py" --video "output/<标题>-成片.mp4" --out "output/<标题>-封面.png"
```
`fast_render.py` 用 CDP JPEG 截图直推 ffmpeg（约 0.16s/帧，3 分钟视频约 6 分钟），比逐帧 PNG 落盘快约 6 倍。

### 8. 验收
- `ffprobe` 核对 1080×1920、12fps、时长与 MP3 一致；
- 从成片抽 4–5 帧（封面、中段章节卡、不同特效字幕、结尾）目视检查：字号够大、不折行断词、顶部固定标题与章节胶囊可见、无平台水印；
- 复核 MP3 首尾转写干净、错别字已修正；
- 附一份 `发布文案.md`（封面大字、3 个备选标题、正文、话题），用 `present_files` 交付 MP4、MP3、封面 PNG、HTML、文案。

## 封面与合规要点（视频号）
- **严禁使用国徽、党徽、国旗、印章及官方标志作为背景或封面装饰。**《中华人民共和国国徽法》明确国徽的使用主体与悬挂场合，个人自媒体视频使用国徽属不当使用，视频号审核也易判违规下架；党徽见《中国共产党党徽党旗条例》。替代元素仅限纯装饰纹样：金色祥云、回纹、绸缎、华表线描、松竹牡丹暗纹、光晕、金线边框等，且所有生图提示词须显式排除上述标志。
- 标题要「勾人但不命令」：用「家里有人准备考、刚进去的，先看完再决定」「点名岗位＋别碰红线＋碰了留痕被查」这类**家庭关联 / 纪律警示**钩子，符合账号「警示震慑而非科普」定位；避免「必须转发给XX」「转给3个人」等诱导转发话术，禁科普化与年轻化梗。
- 不点名攻击具体单位/个人，不做绝对化承诺或收益暗示，不编造官方口径，不写单一省份专属案例或本地梗。
- 固定保留底部弱化提示「个人观点 · 仅供参考 · 无不良引导」（模板已内置，可经 `--footer` 调整）。

## 受众适配规范（40–60 岁男性体制内 + 安卓 63.5%，模板已实现）
- 字幕 7–16 字短句、60–98px 粗体纯白 + 深色描边 + 高不透明深红底板，每屏 ≤ 2 行、每行 ≤ 9 字，按标点断句，安卓小屏与二次压缩下仍清晰。
- 背景选 31–40 庄重深红，压暗留白、少细碎装饰，不喜庆不柔美。
- 6 种特效全保留但收敛幅度（飞入 ±480px/±1.8°、打字机 ≤0.34s、弹入去模糊、擦除利落），稳重不晃眼。
- 顶部固定：金色小标 + 白/金双色主标题 + 章节胶囊；下方字幕卡带关键词金色高亮 + 轻微上移「行走感」+ 底部金色总进度条；3 张整屏章节卡带「第 X 部分」徽标。
