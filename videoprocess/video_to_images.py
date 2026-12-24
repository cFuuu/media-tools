"""把影片切成照片。"""
import argparse
import math
from fractions import Fraction

from imageprocess.common import (
    Plan, Result, Task, ToolError, choice, fresh_path, number, read_file, read_path, run_cli,
)
from videoprocess.common import format_time, probe, read_range, run_ffmpeg


def make_plan(opts: dict) -> Plan:
    video = probe(read_file(opts, "source", "影片"))
    start, length = read_range(opts, video)
    ext = choice(opts, "format", "jpg", ("jpg", "png"), "圖片格式")
    value = number(opts, "rate", 1, 0.01, 3600, "擷取頻率")
    rate = 1 / value if opts.get("rate_unit") == "sec" else value
    rate = min(rate, video.fps) if video.fps else rate
    folder = video.path.with_name(f"{video.path.stem}_images")
    output = read_path(opts, "output", "輸出資料夾") if opts.get("output") else fresh_path(folder)
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ToolError("輸出資料夾必須是空的")
    # 用分數避免小數誤差讓擷取點落到前一格
    rate = Fraction(rate).limit_denominator(100000)
    count = max(1, math.ceil(length * rate - 1e-6))
    plan = Plan({"source": video.path, "start": start, "length": length, "rate": rate, "ext": ext}, output,
                count=count, note=f"擷取範圍 {format_time(length)}，約 {count} 張（{video.width}×{video.height}）",
                samples=[(video.path.name, f"00001.{ext}")])
    if count > 2000:
        plan.warnings.append(f"張數很多（約 {count} 張），會占用較多空間與時間")
    return plan


def run(plan: Plan, task: Task) -> Result:
    o = plan.opts
    plan.output.mkdir(parents=True, exist_ok=True)
    quality = ["-q:v", "2"] if o["ext"] == "jpg" else []
    # 以輸出資料夾為工作目錄，避免路徑中的 % 被當成編號格式
    run_ffmpeg(["-ss", f"{o['start']:.3f}", "-t", f"{o['length']:.3f}", "-i", str(o["source"]), "-an", "-sn",
                "-vf", f"fps={o['rate']}:round=up:start_time=0", *quality, f"%05d.{o['ext']}"],
               o["length"], task, cwd=plan.output)
    return Result(done=sum(1 for _ in plan.output.glob(f"*.{o['ext']}")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="影片檔")
    parser.add_argument("--output", help="輸出資料夾，預設在影片旁邊建立「名稱_images」")
    parser.add_argument("--rate", type=float, default=1, help="擷取頻率")
    parser.add_argument("--rate-unit", choices=("fps", "sec"), default="fps", help="fps：每秒幾張；sec：每幾秒一張")
    parser.add_argument("--start-time", help="開始時間，例如 1:30")
    parser.add_argument("--end-time", help="結束時間")
    parser.add_argument("--format", choices=("jpg", "png"), default="jpg", help="圖片格式")
    run_cli(parser, make_plan, run)
