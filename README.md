# douyin-video · 抖音视频分析 Skill

把一条公开抖音链接或本地视频交给能看图的 AI，按时间找出值得回看的片段。适合把收藏过的教程整理成操作清单，或研究一条短视频是怎样讲清楚一件事的。

> 这条教程里，作者究竟按了哪个键？请把看得清的步骤列出来，标上时间，没拍到的步骤写“未展示”。

脚本在本机提取 JPG 画面和时间清单。AI 助手负责读图、理解与回答。**当前只分析画面和可见字幕，不听音频，不生成逐字稿。**

## 安装

需要 Python 3.10+、Git 和能打开本地图片、运行脚本的 AI 助手。分析公开链接还需要桌面版 Chrome 或 Edge。本地文件可离线抽帧。安装依赖时需要联网。

以下示例将技能安装到用户目录的 `.agents/skills`。如果已有同名目录，请保留原件，在其他目录试用，避免混用两个版本。

**Windows PowerShell**

```powershell
git clone https://github.com/GJY-droid-max/douyin-video.git "$HOME/.agents/skills/douyin-video"
Set-Location "$HOME/.agents/skills/douyin-video"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**macOS / Linux**

```sh
git clone https://github.com/GJY-droid-max/douyin-video.git "$HOME/.agents/skills/douyin-video"
cd "$HOME/.agents/skills/douyin-video"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

打开新的助手会话，输入 `$douyin-video` 并附上链接或本地视频路径。如果助手没有发现技能，请显式指向本仓库的 [SKILL.md](SKILL.md)。只想抽帧也可以直接用命令行。

## 试一次

在仓库目录执行，替换示例中的路径或链接。macOS 和 Linux 把下方解释器路径改成 `.venv/bin/python`。

```powershell
.\.venv\Scripts\python.exe scripts/analyze.py "我的教程.mp4" --out runs
.\.venv\Scripts\python.exe scripts/analyze.py "https://v.douyin.com/替换成短链/" --step 3 --limit 48
```

| 参数 | 作用 |
| --- | --- |
| `--step` | 目标采样间隔，默认 6 秒 |
| `--limit` | 默认最多 36 张，可设为 2 至 240。超出时均匀拉开间距，保留首尾 |
| `--out` | 每次创建独立子目录，默认放在系统临时目录 |
| `--browser` | 默认 `chrome`，已安装 Edge 可用 `msedge`。选用 `chromium` 需要先用同一解释器运行 `-m playwright install chromium` |

输出路径指向 `frames.json`。其中 `frames` 记录每张图片的文件名和估算秒数。例如 `{"seconds": 12.5, "file": "003.jpg"}` 表示第 3 张图片对应约 12.5 秒处。可变帧率素材的时间可能存在误差，抽帧也可能漏过一闪而过的内容。

## 使用边界

- 公开链接模式以临时浏览器会话访问抖音，从页面加载的候选视频中筛掉无法解码或与播放器时长不符的内容。单个候选文件上限 256 MiB。登录要求、地区限制、链接失效和页面变化都可能导致失败。时长相符也要核对画面。
- 只处理有权使用的内容。请勿用来规避访问控制或批量搬运。本地模式支持常见 MP4、MOV、MKV、WebM，具体取决于解码器。
- 脚本不调用大模型服务。在线分析会访问抖音及媒体服务，临时视频在正常退出时清理，图片与清单保留在本机。助手读图时可能将图片发送给其模型服务，敏感资料请先确认处理方式。
- 在 Windows、Python 3.12、Chrome 上实测过公开分享短链和本地 MP4。其他系统与浏览器尚未实测。

## 开发与来源

这是从日常视频分析实践中整理出的公开实现。早期工作流尝试过通用的 `video-analyzer` 方案。这个版本重新编写了技能说明、页面识别、候选校验与抽帧脚本，没有附带旧版代码、视频或用户配置。

依赖 [Playwright](https://github.com/microsoft/playwright-python)、[OpenCV](https://github.com/opencv/opencv-python) 和 [Requests](https://github.com/psf/requests)。它们分别遵循各自的许可证。项目与抖音官方无隶属关系。

运行离线测试（使用已安装依赖的解释器）：

```sh
python -m unittest discover -s tests -v
```

本仓库代码按 [MIT License](LICENSE) 发布。视频及其画面不包含在授权中。
