"""只複製比對資料夾中沒有的圖片（以檔名判斷）。"""
import argparse
import shutil

from imageprocess.common import (
    Plan, Task, ToolError, add_common_args, is_inside, list_images, plan_copies, read_folder,
    read_path, run_cli, run_items,
)


def make_plan(opts: dict) -> Plan:
    source = read_folder(opts, "source", "來源資料夾")
    check = read_folder(opts, "check", "比對資料夾")
    target = read_path(opts, "target", "目的資料夾")
    known = {f.name.lower() for f in list_images(check, {"recursive": opts.get("recursive", True)})}
    files = [f for f in list_images(source, opts, skip=target) if not is_inside(f, target)]
    if not files:
        raise ToolError("沒有符合條件的圖片")
    new = [f for f in files if f.name.lower() not in known]
    items, same = plan_copies(new, target)
    return Plan({}, target, items, skipped=len(files) - len(new) + same, count=len(items),
                samples=[(str(a.relative_to(source)), b.name) for a, b in items[:8]])


def run(plan: Plan, task: Task):
    return run_items(plan, task, shutil.copy2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="來源資料夾")
    parser.add_argument("check", help="用來比對的資料夾")
    parser.add_argument("target", help="目的資料夾")
    add_common_args(parser)
    run_cli(parser, make_plan, run)
