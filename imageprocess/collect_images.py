"""把一或多個資料夾（含子資料夾）的圖片複製到同一個資料夾。"""
import argparse
import shutil

from imageprocess.common import (
    Plan, Task, ToolError, add_common_args, is_inside, list_images, plan_copies, read_folder,
    read_path, run_cli, run_items,
)


def make_plan(opts: dict) -> Plan:
    sources = opts.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ToolError("請選擇來源資料夾")
    folders = [read_folder({"source": s}, "source", "來源資料夾") for s in sources]
    target = read_path(opts, "target", "目的資料夾")
    # 來源互相包含時，同一個檔案只算一次
    files = list(dict.fromkeys(f for folder in folders for f in list_images(folder, opts, skip=target)
                               if not is_inside(f, target)))
    if not files:
        raise ToolError("沒有符合條件的圖片")
    items, skipped = plan_copies(files, target)
    return Plan({}, target, items, skipped=skipped, count=len(items),
                samples=[(str(a), b.name) for a, b in items[:8]])


def run(plan: Plan, task: Task):
    return run_items(plan, task, shutil.copy2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", help="一或多個來源資料夾")
    parser.add_argument("target", help="目的資料夾")
    add_common_args(parser)
    run_cli(parser, make_plan, run)
