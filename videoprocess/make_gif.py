"""把照片資料夾或影片做成 GIF。"""
import argparse
import tempfile
from pathlib import Path

from imageprocess.common import (
    Plan, Result, Task, ToolError, add_common_args, integer, list_images, number, read_path, run_cli,
)
from videoprocess.common import (
    finish_file, first_size, fit_size, format_time, probe, read_pace, read_range, render_frames, run_ffmpeg,
)
from videoprocess.images_to_video import media_output

# 先統計整段畫面的顏色再套用，避免 GIF 出現明顯色塊
PALETTE = "split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a"


def make_plan(opts: dict) -> Plan:
    source = read_path(opts, "source", "照片資料夾或影片")
    width = integer(opts, "width", 480, 16, 1920, "寬度")
    clean = {"source": source, "loop": "0" if opts.get("loop", True) else "-1"}
    if source.is_dir():
        files = list_images(source, opts)
        if not files:
            raise ToolError("沒有符合條件的圖片")
        pace = read_pace(opts, 0.5)
        size = fit_size(first_size(files), width, by_width=True)
        length, count = float(len(files) / pace), len(files)
        clean.update(files=files, pace=pace, size=size)
        samples = [(str(f.relative_to(source)), f"第 {i} 張") for i, f in enumerate(files[:8], start=1)]
        output = media_output(opts, source, ".gif")
    elif source.is_file():
        video = probe(source)
        start, length = read_range(opts, video)
        fps = number(opts, "fps", 10, 1, 50, "每秒張數")
        size = fit_size((video.width, video.height), width, by_width=True)
        count = max(1, round(length * fps))
        clean.update(start=start, length=length, fps=fps, size=size)
        samples = []
        output = media_output(opts, source.with_suffix(""), ".gif")
    else:
        raise ToolError(f"找不到：{source}")
    plan = Plan(clean, output, count=count, samples=samples,
                note=f"長度約 {format_time(length)}，{size[0]}×{size[1]}，共 {count} 格")
    if count > 300:
        plan.warnings.append("格數較多，GIF 可能很大；可縮短時間、降低每秒張數或寬度")
    return plan


def run(plan: Plan, task: Task) -> Result:
    o = plan.opts
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        if "files" in o:
            result = render_frames(o["files"], o["size"], tmp, task, 50)
            seconds, base = float(result.done / o["pace"]), 50
            args = ["-framerate", str(o["pace"]), "-i", "%06d.bmp", "-vf", PALETTE]
        else:
            result, seconds, base = Result(done=1), o["length"], 0
            w, h = o["size"]
            args = ["-ss", f"{o['start']:.3f}", "-t", f"{seconds:.3f}", "-i", str(o["source"]), "-an", "-sn",
                    "-vf", f"fps={o['fps']:g},scale={w}:{h}:flags=lanczos,{PALETTE}"]
        if task.cancelled or not run_ffmpeg([*args, "-loop", o["loop"], "out.gif"], seconds, task,
                                            cwd=tmp, base=base, span=100 - base):
            return Result()
        finish_file(tmp / "out.gif", plan.output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="照片資料夾或影片檔")
    parser.add_argument("--output", help="輸出的 .gif，預設在來源旁邊")
    parser.add_argument("--width", type=int, default=480, help="寬度（像素），只縮小不放大")
    parser.add_argument("--no-loop", dest="loop", action="store_false", help="只播放一次")
    parser.add_argument("--pace", type=float, default=0.5, help="照片：停留秒數或每秒張數")
    parser.add_argument("--pace-unit", choices=("sec", "fps"), default="sec", help="照片：pace 的單位")
    parser.add_argument("--fps", type=float, default=10, help="影片：每秒張數")
    parser.add_argument("--start-time", help="影片：開始時間，例如 1:30")
    parser.add_argument("--end-time", help="影片：結束時間")
    add_common_args(parser)
    run_cli(parser, make_plan, run)
