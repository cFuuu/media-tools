"""把資料夾內的圖片依序編號（直接改原檔名，可復原上一次）。"""
import argparse
import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path

from imageprocess.common import (
    Plan, Result, Task, ToolError, add_common_args, integer, is_inside, list_images, name_samples,
    read_folder, read_prefix, run_cli,
)

UNDO_FILE = Path(__file__).resolve().parents[1] / ".state" / "renumber_undo.json"
# 網頁會定時讀取紀錄，Windows 上讀取中的檔案無法被取代
log_lock = threading.Lock()


def check_safe(folder: Path) -> None:
    """避免誤選範圍太大或系統用的資料夾。"""
    system = [os.environ.get(k) for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")]
    if folder.parent == folder or folder == Path.home() or any(s and is_inside(folder, Path(s)) for s in system):
        raise ToolError(f"為了安全，不能直接對這個位置編號：{folder}")


def make_plan(opts: dict) -> Plan:
    folder = read_folder(opts, "source", "圖片資料夾")
    check_safe(folder)
    prefix = read_prefix(opts)
    start = integer(opts, "start", 1, 0, 999999, "起始數字")
    digits = integer(opts, "digits", 0, 0, 10, "位數")
    files = list_images(folder, opts)
    if not files:
        raise ToolError("沒有符合條件的圖片")

    per_folder = {}
    for file in files:
        per_folder.setdefault(file.parent, []).append(file)
    pairs = []
    for parent, group in per_folder.items():
        width = digits or len(str(start + len(group) - 1))
        for index, file in enumerate(group, start=start):
            pairs.append((file, parent / f"{prefix}{index:0{width}d}{file.suffix.lower()}"))

    sources = {os.path.normcase(src) for src, _ in pairs}
    for _, dst in pairs:
        if dst.exists() and os.path.normcase(dst) not in sources:
            raise ToolError(f"新檔名和不在處理範圍的檔案重複，請改用其他前綴：{dst.name}")
    items = [(a, b) for a, b in pairs if a.name != b.name]
    return Plan({}, folder, items, skipped=len(pairs) - len(items), count=len(items),
                note="會直接更改原檔名，完成後可復原上一次",
                samples=name_samples(items, folder, folder))


def save_log(log: dict) -> None:
    with log_lock:
        UNDO_FILE.parent.mkdir(exist_ok=True)
        temp = UNDO_FILE.with_suffix(".tmp")
        temp.write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")
        for attempt in range(10):
            try:
                temp.replace(UNDO_FILE)
                return
            except PermissionError:
                # 防毒軟體可能短暫占用剛寫入的檔案
                if attempt == 9:
                    raise
                time.sleep(0.1)


def load_log() -> dict:
    with log_lock:
        return json.loads(UNDO_FILE.read_text(encoding="utf-8"))


def restore(log: dict) -> None:
    """依紀錄還原；phase 用來判斷中斷時檔案停在哪個名稱。"""
    entries = [(Path(old), Path(tmp), Path(new)) for old, tmp, new in log["files"]]
    current = {os.path.normcase(new) for _, _, new in entries} if log["phase"] == 2 else set()
    for old, tmp, new in entries:
        here = tmp if tmp.exists() else (old if log["phase"] == 1 else new)
        if not here.exists():
            raise ToolError(f"找不到檔案，無法復原：{here}")
        if here != old and old.exists() and os.path.normcase(old) not in current:
            raise ToolError(f"原檔名已被其他檔案使用，無法復原：{old}")
    if log["phase"] == 2:
        for _, tmp, new in entries:
            if not tmp.exists():
                os.rename(new, tmp)
        log["phase"] = 1
        save_log(log)
    for old, tmp, _ in entries:
        if tmp.exists():
            os.rename(tmp, old)
    with log_lock:
        UNDO_FILE.unlink(missing_ok=True)


def run(plan: Plan, task: Task) -> Result:
    if not plan.items:
        return Result(skipped=plan.skipped)
    # 先全部改成暫存檔名再編號，避免新檔名撞到尚未處理的檔案
    token = uuid.uuid4().hex[:8]
    entries = [(src, src.with_name(f"__renumber_{token}_{i}{src.suffix}"), dst)
               for i, (src, dst) in enumerate(plan.items)]
    log = {"folder": str(plan.output), "phase": 1, "files": [[str(p) for p in e] for e in entries]}
    save_log(log)
    try:
        for index, (src, tmp, _) in enumerate(entries, start=1):
            os.rename(src, tmp)
            task.update(index / len(entries) * 50)
        log["phase"] = 2
        save_log(log)
        for index, (_, tmp, dst) in enumerate(entries, start=1):
            os.rename(tmp, dst)
            task.update(50 + index / len(entries) * 50)
    except OSError as e:
        try:
            restore(log)
        except OSError as again:
            raise ToolError(f"編號中斷且無法自動還原，請關閉使用中的檔案後按「復原」：{again}") from e
        raise ToolError(f"檔案可能正被使用，已全部還原：{e}") from e
    return Result(done=len(entries), skipped=plan.skipped)


def last_run() -> dict | None:
    try:
        log = load_log()
        return {"folder": log["folder"], "count": len(log["files"])}
    except (OSError, ValueError, KeyError):
        return None


def undo() -> dict:
    info = last_run()
    if not info:
        raise ToolError("沒有可以復原的編號")
    restore(load_log())
    return info


if __name__ == "__main__":
    if sys.argv[1:] == ["--undo"]:
        try:
            print("已復原 {count} 個檔名：{folder}".format(**undo()))
        except (ToolError, OSError) as e:
            sys.exit(f"錯誤：{e}")
        sys.exit()
    parser = argparse.ArgumentParser(description=__doc__, epilog="只加 --undo 可復原上一次編號")
    parser.add_argument("source", help="圖片資料夾")
    parser.add_argument("--prefix", default="", help="編號前綴")
    parser.add_argument("--start", type=int, default=1, help="起始數字")
    parser.add_argument("--digits", type=int, default=0, help="編號位數，0 為自動")
    add_common_args(parser)
    run_cli(parser, make_plan, run)
