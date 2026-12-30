# 录屏转大字字幕竖屏视频（视频号）

把一段录屏口播直接做成可发视频号的成品：**裁净首尾废话的 MP3 + 1080×1920 红色大字字幕 MP4 + 封面 PNG + 可离线播放 HTML + 发布文案**。

仓库根目录本身就是一个完整的 WorkBuddy 技能（`SKILL.md` + `scripts/` + `assets/` + `references/`），包含 40 张可直接使用的红色背景图，**克隆下来装好依赖即可用**。

## 适用场景与默认受众
- 场景：用户发来录屏（本地视频 / 分享链接）与逐字文案，要求去掉前后一两秒试音、杂音，再用原声做一期大字字幕竖屏视频。
- 默认受众预设 `mature-male`：实测账号粉丝 **男 79.64%、40+ 占 71.24%、安卓 63.50%**，内容定位为**纪检/廉政纪律警示震慑而非科普**。
- 据此默认：庄重深红背景（31–40 号，无花卉碎金、压暗大留白）、7–16 字短句、60–98px 粗体纯白深描边、高不透明深压底板、6 种收敛幅度的进出特效、按中文词边界智能断行。

## 目录结构
```
.
├── SKILL.md                       # 技能入口与工作流
├── references/workflow.md         # 完整分步说明、参数与验收清单
├── scripts/
│   ├── audio_tools.py             # extract / inspect / trim：提取、静音探测、裁切 MP3
│   ├── build_timeline.py          # 修正文案与 ASR 字符级对齐、分句、特效分配
│   ├── build_html.py              # 组装独立离线 HTML（封面/标题/关键词/背景/账号规范开关）
│   ├── fast_render.py             # CDP JPEG 管道直推 ffmpeg，约 0.16s/帧
│   └── make_cover.py              # 从成片提取封面 PNG
└── assets/
    ├── template.html              # 9:16 动画模板（纯 JS __wbSeek(t) 逐帧确定性渲染）
    ├── red-bg.png / red-bg-1080.jpg
    └── backgrounds/
        ├── bg_01.jpg .. bg_40.jpg # 40 张备用背景，31–40 为中年男性向庄重深红
        ├── 背景图总览.jpg
        ├── 庄重深红系列总览.jpg
        └── 背景图目录.md          # 编号、风格与选题建议
```

## 安装

### 环境依赖
- Python 3.9+
- `ffmpeg` / `ffprobe` 在 PATH 中
- Edge / Chrome / Chromium 任一（无头截图；脚本自动探测 `msedge` / `microsoft-edge` / `google-chrome` / `chromium` 及常见安装路径）
- Python 依赖：
  ```bash
  pip install -r requirements.txt
  ```
- 中文字体：Windows 自带微软雅黑/黑体；macOS 自带苹方；Linux 建议安装 `fonts-noto-cjk`。

### 作为 WorkBuddy 技能使用（推荐）
```bash
git clone https://github.com/openclawzhangchong/yuyin-dazi-weixin-shipinghao.git
# 复制或软链到用户技能目录（目录名需与 SKILL.md 的 name 一致）
cp -r yuyin-dazi-weixin-shipinghao ~/.workbuddy/skills/screenrecord-big-subtitle-video
```
Windows PowerShell：
```powershell
git clone https://github.com/openclawzhangchong/yuyin-dazi-weixin-shipinghao.git
Copy-Item -Recurse yuyin-dazi-weixin-shipinghao "$env:USERPROFILE\.workbuddy\skills\screenrecord-big-subtitle-video"
```
刷新 WorkBuddy 技能列表后，直接发录屏与文案即可自动触发。

### 命令行独立使用
在仓库根目录执行（下例 `SK=.`；若安装到技能目录则设为该目录）：

```bash
SK=.

# 1. 提取原始音频并查看首尾静音候选
python "$SK/scripts/audio_tools.py" extract --source recording.mp4 --out raw_audio.mp3
python "$SK/scripts/audio_tools.py" inspect --audio raw_audio.mp3

# 2. 用转写比对原文，确认首尾废话边界后裁切（示例）
python "$SK/scripts/audio_tools.py" trim --audio raw_audio.mp3 \
  --start 1.62 --end 196.86 --out narration.mp3

# 3. 导出语音起始点，并把「修正错别字后的原文」逐行写入 script.txt
python "$SK/scripts/audio_tools.py" inspect --audio narration.mp3 --speech-starts starts.txt

# 4. 对齐生成字幕时间轴（asr.txt 为带时间戳转写，见下方格式）
python "$SK/scripts/build_timeline.py" --asr asr.txt --script script.txt \
  --speech-starts starts.txt --duration 195.24 --out timeline.json

# 5. 生成 HTML（默认 bg_31 庄重深红；可 --bg-index 1..40 换背景）
python "$SK/scripts/build_html.py" --timeline timeline.json --out episode.html \
  --title "视频号标题" --title-main "主标题" --title-accent "金色强调标题" \
  --cover-line1 "封面行1" --cover-line2 "封面金色大字" --cover-line3 "封面副标" \
  --cover-sub "家里有人准备考、刚进去的<br>先看完再决定" \
  --keywords "关键词1,关键词2,..." --bg-index 31

# 6. 渲染 MP4 并导出封面
python "$SK/scripts/fast_render.py" --html episode.html --audio narration.mp3 \
  --duration 195.24 --out episode.mp4
python "$SK/scripts/make_cover.py" --video episode.mp4 --out cover.png
```

`asr.txt` 支持两种格式：
- `[0:0.000,0:3.550,0]  纪委监委哪个部门最好？`（每行一段）
- JSON 数组 `[{"start": 0.0, "end": 3.55, "text": "..."}]`

`script.txt` 一行一段；章节行写作 `一、纪检监察室`、`二、案件审理室`，会自动生成整屏章节卡。

### 账号规范开关（可选）
仅用于「智策Ai纪检利器 / AI监督系列」视频：
- `--brand-cover "智策Ai纪检利器"`：品牌字**只出现在封面**
- `--series-episode 12`：片尾 4.5 秒显示「AI监督系列 第 12 期」大字角标
- `--simulation-note "模拟演示·非真实案例"`：出现模拟数字/后台画面时的水印

## 合规提醒
- **禁止在背景或封面加入国徽、党徽、国旗、印章及官方标志。**《中华人民共和国国徽法》限定国徽使用主体与场合，个人自媒体视频使用国徽属不当使用且易被平台判违规下架；党徽亦受《中国共产党党徽党旗条例》约束。
- 封面标题用「点名岗位＋别碰红线」「家里有人准备考、刚进去的，先看完再决定」这类钩子，不使用「必须转发给XX」等诱导转发话术；不点名攻击具体单位或个人，不做绝对化承诺或收益暗示。
- 所有背景均为 AI 生成纯装饰纹样，无文字、无徽章、无标志，已逐张目视排查。

## 许可证
MIT，见 [LICENSE](LICENSE)。
