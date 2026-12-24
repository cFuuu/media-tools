"""把資料夾內的照片依檔名順序做成 MP4 影片。"""
import argparse
import tempfile
from pathlib import Path

from imageprocess.common import (
    Plan, Result, Task, ToolError, add_common_args, choice, list_images, read_folder, read_path, run_cli,
)
from videoprocess.common import (
    finish_file, first_size, fit_size, format_time, read_pace, render_frames, run_ffmpeg,
)

SIZES = {"auto": None, "1920x1080": (1920, 1080), "1280x720": (1280, 720),
         "1080x1920": (1080, 1920), "1080x1080": (1080, 1080)}


def media_output(opts: dict, folder: Path, suffix: str) -> Path:
    """預設輸出到圖片資料夾旁邊，檔名與資料夾相同。"""
    if opts.get("output"):
        output = read_path(opts, "output", "輸出檔案")
        if output.suffix.lower() != suffix:
            raise ToolError(f"輸出檔名必須以 {suffix} 結尾")
        if output.exists():
            raise ToolError(f"輸出檔案已存在：{output}")
        return output
    parent, name = (folder.parent, folder.name) if folder.name else (folder, "images")
    output, n = parent / f"{name}{suffix}", 2
    while output.exists():
        output, n = parent / f"{name}_{n}{suffix}", n + 1
    return output


def make_plan(opts: dict) -> Plan:
    folder = read_folder(opts, "source", "圖片資料夾")
    size = SIZES[choice(opts, "size", "auto", SIZES, "解析度")]
    pace = read_pace(opts, 2)
    files = list_images(folder, opts)
    if not files:
        raise ToolError("沒有符合條件的圖片")
    size = size or fit_size(first_size(files), 1920)
    output = media_output(opts, folder, ".mp4")
    return Plan({"files": files, "size": size, "pace": pace}, output, count=len(files),
                note=f"影片長度約 {format_time(float(len(files) / pace))}，{size[0]}×{size[1]}",
                samples=[(str(f.relative_to(folder)), f"第 {i} 張") for i, f in enumerate(files[:8], start=1)])


def run(plan: Plan, task: Task) -> Result:
    pace = plan.opts["pace"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        result = render_frames(plan.opts["files"], plan.opts["size"], tmp, task, 50)
        seconds = float(result.done / pace)
        if task.cancelled or not run_ffmpeg(
                ["-framerate", str(pace), "-i", "%06d.bmp", "-vf", f"fps={max(30, float(pace)):g},format=yuv420p",
                 "-c:v", "libx264", "-crf", "20", "-movflags", "+faststart", "-t", f"{seconds:.3f}", "out.mp4"],
                seconds, task, cwd=tmp, base=50, span=50):
            return Result()
        finish_file(tmp / "out.mp4", plan.output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="圖片資料夾")
    parser.add_argument("--output", help="輸出的 .mp4，預設在資料夾旁邊")
    parser.add_argument("--pace", type=float, default=2, help="停留秒數或每秒張數")
    parser.add_argument("--pace-unit", choices=("sec", "fps"), default="sec", help="sec：每張停留秒數；fps：每秒幾張")
    parser.add_argument("--size", choices=SIZES, default="auto", help="解析度，auto 依第一張圖片")
    add_common_args(parser)
    run_cli(parser, make_plan, run)
