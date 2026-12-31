# bili-transcript

B站 / 抖音视频字幕提取与转写工具，也支持本地音视频文件转文字。

## 技术框架设计（脚本版）

- 运行环境：uv + Python 3.12
- 入口层：CLI 脚本，输入 B站 URL/BV 号、抖音链接或本地文件路径
- 采集层：yt-dlp 获取视频信息、字幕、音频流；抖音撞签名墙时走无登录直连兜底
- 转码层：ffmpeg 提取/转为标准 wav
- 识别层：优先读取现成字幕；无字幕则用 faster-whisper 转写
- 输出层：生成 txt / srt / json

## 技术栈

- uv
- Python 3.12
- yt-dlp
- ffmpeg
- faster-whisper

## 安装

安装 Python 依赖：

```bash
uv sync
```

## 使用

```bash
uv run bili-transcript --help
uv run bili-transcript "https://www.bilibili.com/video/BV1UyDzBpEeo/"
uv run bt "https://www.bilibili.com/video/BV1UyDzBpEeo/"
```

抖音分享链接（整段分享文案也可以直接粘贴，会自动抽取其中的 URL）：

```bash
uv run bili-transcript "https://v.douyin.com/xxxx/"
```

本地音视频文件（跳过下载，直接转码转写）：

```bash
uv run bili-transcript "D:\video.mp4"
```

## 其他常用命令

最简用法：

```bash
uv run bili-transcript "https://www.bilibili.com/video/BV1UyDzBpEeo/" --cookies-from-browser chrome
```

输出全部格式：

```bash
uv run bili-transcript "https://www.bilibili.com/video/BV1UyDzBpEeo/" -f all -o "./output" --cookies-from-browser chrome
```

强制走音频转写：

```bash
uv run bili-transcript "https://www.bilibili.com/video/BV1UyDzBpEeo/" --force-whisper --cookies-from-browser chrome
```

## 常用参数

- `-f, --format`：输出格式，可选 `txt`、`srt`、`json`、`all`
- `-o, --output`：输出目录
- `--cookies-from-browser`：从浏览器读取 cookies，例如 `chrome`
- `--force-whisper`：忽略现成字幕，强制下载音频并转写
- `-m, --model`：Whisper 模型大小，如 `base`、`small`
- `-l, --lang`：识别语言，默认 `auto`

## 下载 B 站视频 / 合集

主流程只取音频用于转写；要保存完整 mp4（含 UGC 合集的全部集数）用 `scripts/download_bili_collection.py`：

```bash
.venv\Scripts\python.exe scripts/download_bili_collection.py BV1pV411J7qj --list
.venv\Scripts\python.exe scripts/download_bili_collection.py BV1pV411J7qj
```

合集结构、画质与 cookie、ffmpeg 合并以及本机环境踩坑见 `docs/bilibili-download.md`。

## 提取的 MP4 存放与位置台账

- 项目只入库转写稿，MP4 不入库；台账文件 `output/media_locations.json` 和 `output/media_locations.md` 随项目提交，记录每个视频当前在哪台机器、哪个路径。
- 下载完成后脚本会自动登记本地路径；也可手动登记：
  ```bash
  .venv\Scripts\python.exe scripts/media_store.py register "output\xxx.mp4"
  ```
- 华为每日提交前执行，把登记的本地 MP4 移到 `E:\bili-transcript-media\` 并记为 E 盘：
  ```bash
  .venv\Scripts\python.exe scripts/media_store.py move-to-e
  ```
- 回到台式后，把文件从 E 盘移到台式目录，再执行 `adopt` 更新为台式当前位置（历史保留 E 盘迁入记录）：
  ```bash
  .venv\Scripts\python.exe scripts/media_store.py adopt "D:\某处\xxx.mp4" --note "从E盘移到台式"
  ```
- 查看全部视频当前位置：`.venv\Scripts\python.exe scripts/media_store.py status`

## AI Skill

本项目附带一个 AI agent skill（`.skills/fetching-bilibili-transcripts/`），可自动识别用户意图并调用本工具获取 B 站视频文字稿。将 skill 目录复制到 `~/.agents/skills/` 即可启用。
