"""把各種圖片轉成 JPG，輸出到新資料夾，不更動原檔。"""
import argparse
import os
import re
import shutil
import tempfile
from pathlib import Path

from PIL import Image

from imageprocess.common import (
    FORMATS, Plan, Task, ToolError, add_common_args, choice, fresh_folder, integer,
    is_inside, list_images, load_rgb, name_samples, read_folder, read_path, read_prefix, reason, run_cli,
    run_items,
)

GPS_TAG = 0x8825


def make_plan(opts: dict) -> Plan:
    source = read_folder(opts, "source", "來源資料夾")
    output = read_path(opts, "output", "輸出資料夾") if opts.get("output") else fresh_folder(source, "_jpg")
    if is_inside(source, output):
        raise ToolError("輸出資料夾不能是來源本身或它的上層")
    formats = opts.get("formats") or list(FORMATS)
    if not isinstance(formats, list) or any(f not in FORMATS for f in formats):
        raise ToolError("格式不正確")
    background = opts.get("background") or "#ffffff"
    if not isinstance(background, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", background):
        raise ToolError("背景顏色格式不正確")
    clean = {
        "quality": integer(opts, "quality", 95, 60, 95, "品質"),
        "max_side": integer(opts, "max_side", 0, 0, 20000, "長邊上限"),
        "background": background,
        "strip_gps": bool(opts.get("strip_gps")),
        "reencode": bool(opts.get("reencode")),
    }
    min_side = integer(opts, "min_side", 0, 0, 20000, "最小長邊")
    numbered = choice(opts, "naming", "keep", ("keep", "number"), "檔名規則") == "number"
    prefix = read_prefix(opts)
    start = integer(opts, "start", 1, 0, 999999, "起始數字")
    digits = integer(opts, "digits", 4, 0, 10, "位數")

    exts = tuple(ext for f in formats for ext in FORMATS[f])
    files = list_images(source, opts, exts, skip=output)
    total = len(files)
    if min_side:
        files = [f for f in files if not is_small(f, min_side)]
    if not files:
        raise ToolError("沒有符合條件的圖片")

    per_folder = {}
    for file in files:
        per_folder.setdefault(file.parent, []).append(file)
    items = []
    for folder, group in per_folder.items():
        target = output / folder.relative_to(source)
        width = digits or len(str(start + len(group) - 1))
        taken = set()
        for index, file in enumerate(group, start=start):
            stem = f"{prefix}{index:0{width}d}" if numbered else file.stem
            name, n = f"{stem}.jpg", 2
            while name.lower() in taken or (target / name).exists():
                name, n = f"{stem}_{n}.jpg", n + 1
            taken.add(name.lower())
            items.append((file, target / name))
    return Plan(clean, output, items, skipped=total - len(files), count=len(items),
                samples=name_samples(items, source, output))


def is_small(path: Path, min_side: int) -> bool:
    try:
        with Image.open(path) as im:
            return max(im.size) < min_side
    except Exception:
        return False  # 讀不到的留到執行時回報失敗


def can_copy(path: Path, opts: dict) -> bool:
    """原本就是 JPG 且不需要調整時直接複製，避免重新壓縮。"""
    if opts["reencode"]:
        return False
    with Image.open(path) as im:
        if im.format not in ("JPEG", "MPO"):
            return False
        if opts["max_side"] and max(im.size) > opts["max_side"]:
            return False
        # XMP 也可能記錄位置，有的話一併重新轉存
        if opts["strip_gps"] and (im.getexif().get_ifd(GPS_TAG) or b"exif:GPS" in (im.info.get("xmp") or b"")):
            return False
        im.load()  # 確認檔案沒有損壞
    return True


def convert(src: Path, dst: Path, opts: dict) -> None:
    if can_copy(src, opts):
        shutil.copy2(src, dst)
        return
    img, exif, icc = load_rgb(src, opts["background"])
    if opts["max_side"]:
        img.thumbnail((opts["max_side"], opts["max_side"]), Image.Resampling.LANCZOS)
    if opts["strip_gps"] and GPS_TAG in exif:
        del exif[GPS_TAG]
    try:
        img.save(dst, "JPEG", quality=opts["quality"], optimize=True, exif=exif, icc_profile=icc)
        stat = src.stat()
        os.utime(dst, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    except Exception:
        dst.unlink(missing_ok=True)
        raise


def trial(plan: Plan, limit: int = 3) -> list[dict]:
    """試轉幾張到暫存資料夾，比較檔案大小。"""
    step = max(1, len(plan.items) // limit)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for index, (src, _) in enumerate(plan.items[::step][:limit]):
            dst = Path(tmp) / f"{index}.jpg"
            try:
                convert(src, dst, plan.opts)
                rows.append({"name": src.name, "before": src.stat().st_size, "after": dst.stat().st_size})
            except Exception as e:
                rows.append({"name": src.name, "error": reason(e)})
    return rows


def run(plan: Plan, task: Task):
    return run_items(plan, task, lambda src, dst: convert(src, dst, plan.opts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="來源資料夾")
    parser.add_argument("--output", help="輸出資料夾，預設在來源旁邊建立「名稱_jpg」")
    parser.add_argument("--quality", type=int, default=95, help="品質 60-95")
    parser.add_argument("--max-side", type=int, default=0, help="長邊上限（像素），0 為不縮小")
    parser.add_argument("--background", default="#ffffff", help="透明背景填色")
    parser.add_argument("--strip-gps", action="store_true", help="移除 GPS 位置")
    parser.add_argument("--reencode", action="store_true", help="原本是 JPG 的也重新轉存")
    parser.add_argument("--formats", nargs="+", choices=FORMATS, help="只處理這些格式")
    parser.add_argument("--min-side", type=int, default=0, help="略過長邊小於此值的圖片")
    parser.add_argument("--naming", choices=("keep", "number"), default="keep", help="保留檔名或編號")
    parser.add_argument("--prefix", default="", help="編號前綴")
    parser.add_argument("--start", type=int, default=1, help="起始數字")
    parser.add_argument("--digits", type=int, default=4, help="編號位數，0 為自動")
    add_common_args(parser)
    run_cli(parser, make_plan, run)
