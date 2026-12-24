"""影片工具共用：呼叫 ffmpeg、讀取影片資訊與準備畫面。"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageOps

from imageprocess.common import Result, Task, ToolError, load_rgb, number, reason

LOCAL_BIN = Path(__file__).resolve().parents[1] / "ffmpeg" / "bin"


@dataclass
class Video:
    path: Path
    duration: float
    width: int
    height: int
    fps: float


def find_tool(name: str) -> str:
    # 與影片下載相同：專案內有 ffmpeg/bin 時優先使用
    found = shutil.which(name, path=str(LOCAL_BIN)) or shutil.which(name)
    if not found:
        raise ToolError("找不到 ffmpeg，請執行 setup.bat；剛安裝完請登出 Windows 再登入")
    return found


def probe(path: Path) -> Video:
    res = subprocess.run(
        [find_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-of", "json", "-show_entries",
         "format=duration:stream=width,height,avg_frame_rate,duration:stream_side_data=rotation", str(path)],
        capture_output=True, stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
    try:
        data = json.loads(res.stdout)
        stream = data["streams"][0]
        duration = float(data.get("format", {}).get("duration") or stream["duration"])
        width, height = int(stream["width"]), int(stream["height"])
        fps = float(Fraction(stream["avg_frame_rate"]))
    except (ValueError, KeyError, IndexError, ZeroDivisionError):
        raise ToolError(f"無法讀取影片：{path.name}") from None
    if any(abs(int(d.get("rotation", 0))) % 180 == 90 for d in stream.get("side_data_list", [])):
        width, height = height, width
    if duration <= 0:
        raise ToolError(f"無法讀取影片長度：{path.name}")
    return Video(path, duration, width, height, fps)


def parse_time(value, label: str) -> float | None:
    """接受秒數或 分:秒、時:分:秒。"""
    text = str(value if value is not None else "").strip()
    if not text:
        return None
    if not re.fullmatch(r"(\d+:){0,2}\d+(\.\d+)?", text):
        raise ToolError(f"{label}格式不正確，請輸入秒數或 分:秒，例如 1:30")
    seconds = 0.0
    for part in text.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def read_range(opts: dict, video: Video) -> tuple[float, float]:
    """回傳開始時間與長度。"""
    start = parse_time(opts.get("start_time"), "開始時間") or 0.0
    end = parse_time(opts.get("end_time"), "結束時間")
    end = video.duration if end is None else min(end, video.duration)
    if start >= end:
        raise ToolError(f"開始時間必須早於結束時間與影片長度（{format_time(video.duration)}）")
    return start, end - start


def read_pace(opts: dict, default: float) -> Fraction:
    """每張停留秒數，或每秒幾張；一律換算成每秒張數。"""
    if opts.get("pace_unit") == "fps":
        return Fraction(number(opts, "pace", 10, 0.1, 60, "每秒張數")).limit_denominator(1000)
    return 1 / Fraction(number(opts, "pace", default, 0.02, 60, "每張停留秒數")).limit_denominator(1000)


def format_time(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f} 秒"
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} 分 {rest} 秒"


def run_ffmpeg(args: list[str], seconds: float, task: Task, cwd: Path | None = None,
               base: float = 0, span: float = 100) -> bool:
    """執行 ffmpeg 並回報進度；取消時回傳 False。"""
    cmd = [find_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
           "-progress", "pipe:1", "-nostats", *args]
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=log,
                                encoding="utf-8", errors="replace")
        with proc:
            for line in proc.stdout:
                if task.cancelled:
                    proc.kill()
                    break
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.isdecimal():
                    task.update(base + min(1, int(value) / 1e6 / seconds) * span)
        if task.cancelled:
            return False
        if proc.returncode:
            log.seek(0)
            lines = log.read().decode("utf-8", "replace").strip().splitlines()
            raise ToolError(f"ffmpeg 處理失敗：{lines[-1] if lines else proc.returncode}")
    return True


def first_size(files: list[Path]) -> tuple[int, int]:
    """以第一張可讀取的圖片決定畫面比例。"""
    for file in files:
        try:
            return load_rgb(file)[0].size
        except Exception:
            continue
    raise ToolError("圖片都無法讀取")


def fit_size(size: tuple[int, int], limit: int, by_width: bool = False) -> tuple[int, int]:
    """等比例縮小到上限內，並取偶數（H.264 的限制）。"""
    scale = min(1, limit / (size[0] if by_width else max(size)))
    return tuple(max(2, round(v * scale / 2) * 2) for v in size)


def render_frames(files: list[Path], size: tuple[int, int], folder: Path, task: Task, span: float) -> Result:
    """把圖片等比例縮放並補黑邊，存成連續編號的畫面。"""
    result = Result()
    for index, file in enumerate(files, start=1):
        if task.cancelled:
            break
        try:
            img = ImageOps.pad(load_rgb(file, "#000000")[0], size, Image.Resampling.LANCZOS, color="black")
            result.done += 1
            img.save(folder / f"{result.done:06d}.bmp")
        except Exception as e:
            result.failed.append(f"{file.name}：{reason(e)}")
        task.update(index / len(files) * span)
    if not result.done and not task.cancelled:
        raise ToolError("圖片都無法讀取")
    return result


def finish_file(temp: Path, output: Path) -> None:
    """完成後才移到正式位置，避免留下不完整的檔案。"""
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ToolError(f"輸出檔案已存在：{output.name}")
    shutil.move(os.fspath(temp), output)
