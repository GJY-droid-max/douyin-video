"""Sample public Douyin clips or local videos for a vision-capable assistant."""
import argparse
import json
import math
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import cv2

MAX_BYTES = 256 * 1024 * 1024
LINK = re.compile(r"https://(?:v\.douyin\.com/[A-Za-z0-9_-]+|"
                  r"(?:www\.)?douyin\.com/video/[0-9]+)"
                  r"/?(?=$|[\s?#，。！、,;；）)])", re.I)


def share_url(text):
    links = LINK.findall(text.replace("\\:", ":"))
    if len(links) != 1:
        raise ValueError("请提供一条抖音短链、作品链接或本地视频路径。")
    return links[0]


def trusted(url, suffix):
    try:
        u = urlsplit(url)
        host = u.hostname or ""
        return (u.scheme == "https" and u.port in (None, 443)
                and u.username is None and "\\" not in u.netloc
                and (host == suffix or host.endswith("." + suffix)))
    except ValueError:
        return False


def discover(link, channel):
    from playwright.sync_api import sync_playwright, Error
    candidates = {}

    def record(response):
        if not trusted(response.url, "douyinvod.com"):
            return
        headers = response.headers
        if not headers.get("content-type", "").startswith("video/"):
            return
        total = headers.get("content-range", "").split("/")[-1]
        if not total.isdigit():
            total = headers.get("content-length", "0")
        size = int(total) if total.isdigit() else 0
        if size <= MAX_BYTES:
            candidates[response.url] = max(size, candidates.get(response.url, 0))

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=channel, headless=True)
            try:
                page = browser.new_page(accept_downloads=False)
                def guard(route):
                    r = route.request
                    if r.is_navigation_request() and not trusted(r.url, "douyin.com"):
                        return route.abort()
                    route.continue_()
                page.route("**/*", guard)
                page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(2000)
                page.on("response", record)
                page.goto(link, wait_until="domcontentloaded", timeout=35000)
                for _ in range(30):
                    page.wait_for_timeout(500)
                    # Ignore tiny background players and off-screen recommendations.
                    duration = page.evaluate("""() => {
                      const list = [...document.querySelectorAll("video")]
                        .map(v => ({v, r: v.getBoundingClientRect()}))
                        .filter(({v,r}) => v.videoWidth && Number.isFinite(v.duration)
                          && r.width > 80 && r.height > 80 && r.top < innerHeight
                          && r.bottom > 0 && r.left < innerWidth && r.right > 0)
                        .sort((a,b) => b.r.width*b.r.height - a.r.width*a.r.height);
                      return list[0]?.v.duration || 0;
                    }""")
                    if duration and candidates:
                        break
                path = urlsplit(page.url).path
                if not re.fullmatch(r"/video/\d+/?", path) or not duration or not candidates:
                    raise ValueError("未获取到公开正片。请检查链接、访问限制或改用本地文件。")
                if "/video/" in link and path.rstrip("/") != urlsplit(link).path.rstrip("/"):
                    raise ValueError("页面跳转到了其他作品，已停止。")
                return (duration, sorted(candidates, key=candidates.get, reverse=True),
                        path.strip("/").split("/")[-1])
            finally:
                browser.close()
    except Error:
        raise ValueError("浏览器启动或访问失败。请检查 Chrome、网络，或换用本地视频。") from None


def fetch_verified(link, channel, target):
    import requests
    duration, urls, video_id = discover(link, channel)
    for url in urls[:5]:
        try:
            with requests.get(url, headers={"Referer": "https://www.douyin.com/"},
                              stream=True, allow_redirects=False, timeout=(10, 20)) as r:
                if r.status_code != 200 or not r.headers.get("Content-Type", "").startswith("video/"):
                    continue
                deadline = time.monotonic() + 100
                with target.open("wb") as output:
                    for chunk in r.iter_content(128 * 1024):
                        if output.tell() + len(chunk) > MAX_BYTES or time.monotonic() > deadline:
                            raise ValueError("文件过大或请求超时。")
                        output.write(chunk)
            _, _, seconds = probe(target)
            if abs(seconds - duration) <= max(0.4, duration * 0.005):
                return video_id
        except (requests.RequestException, ValueError, cv2.error):
            continue
    raise ValueError("没有找到可解码且时长匹配的正片（上限 256 MiB）。可使用本地文件。")


def probe(path):
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not math.isfinite(fps) or fps <= 0 or count < 1 or not cap.read()[0]:
            raise ValueError("视频无法解码或没有画面。")
        return fps, count, count / fps
    finally:
        cap.release()


def indices(count, fps, step, limit):
    # Include the ending even when a long clip reaches the image budget.
    if count == 1:
        return [0]
    n = min(count, limit, math.ceil((count - 1) / fps / step) + 1)
    return [round(i * (count - 1) / (n - 1)) for i in range(n)]


def sample(path, output, step, limit, video_id=None):
    fps, count, seconds = probe(path)
    frames = []
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    try:
        for index in indices(count, fps, step, limit):
            if index and not cap.set(cv2.CAP_PROP_POS_FRAMES, index):
                raise ValueError("视频不支持定位，请先转为常规 MP4。")
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"第 {index} 帧解码失败，未生成完整清单。")
            height, width = frame.shape[:2]
            scale = min(1, 1280 / max(height, width))
            if scale < 1:
                frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
            if not ok:
                raise ValueError("图片编码失败。")
            name = f"{len(frames)+1:03d}.jpg"
            (output / name).write_bytes(buf.tobytes())
            frames.append({"seconds": round(index / fps, 3), "file": name})
    finally:
        cap.release()
    data = {"video_id": video_id, "duration_seconds": round(seconds, 3),
            "audio_analyzed": False, "frames": frames}
    manifest = output / "frames.json"
    manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"{seconds:.2f} 秒，{len(frames)} 张抽帧，无音频分析。\n{manifest.resolve()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="抖音链接、分享文本或本地视频")
    parser.add_argument("--step", type=float, default=6, help="目标间隔（秒）")
    parser.add_argument("--limit", type=int, default=36, help="最多图片数")
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()))
    parser.add_argument("--browser", choices=["chrome", "msedge", "chromium"], default="chrome")
    args = parser.parse_args()
    if not (0.1 <= args.step <= 3600 and 2 <= args.limit <= 240):
        parser.error("间隔须为 0.1–3600 秒，图片上限须为 2–240。")
    try:
        source = args.source.strip()
        if "://" in source or "douyin.com/" in source.lower():
            link = share_url(source)
        else:
            link = None
            local = Path(source).expanduser()
            if not local.is_file() or local.suffix.lower() not in {".mp4", ".mov", ".webm", ".mkv"}:
                raise ValueError("请提供抖音视频链接或现有 MP4、MOV、WebM、MKV 文件。")
        args.out.mkdir(parents=True, exist_ok=True)
        output = Path(tempfile.mkdtemp(prefix="douyin-", dir=args.out))
        if link:
            with tempfile.TemporaryDirectory() as scratch:
                video = Path(scratch) / "source.mp4"
                video_id = fetch_verified(link, args.browser, video)
                sample(video, output, args.step, args.limit, video_id)
        else:
            sample(local, output, args.step, args.limit)
    except (OSError, ValueError, cv2.error) as exc:
        parser.exit(1, f"分析失败：{exc}\n")


if __name__ == "__main__":
    main()
