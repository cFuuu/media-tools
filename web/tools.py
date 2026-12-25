"""照片與影片工具的網頁 API：選擇、預覽、排程執行與復原。"""
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(WEB_DIR.parent))

from imageprocess import collect_images, convert_to_jpg, copy_new_images, renumber_images
from imageprocess.common import CONVERT_EXTS, Task, ToolError
from videoprocess import images_to_video, make_gif, video_to_images

TOOLS = {
    "convert": ("轉成 JPG", convert_to_jpg),
    "renumber": ("重新編號", renumber_images),
    "collect": ("集中圖片", collect_images),
    "copy_new": ("只複製新圖片", copy_new_images),
    "video_to_images": ("影片 → 照片", video_to_images),
    "images_to_video": ("照片 → 影片", images_to_video),
    "images_to_gif": ("照片 → GIF", make_gif),
    "video_to_gif": ("影片 → GIF", make_gif),
}
ENDED = ("done", "error", "cancelled")
MAX_FAILED = 50

tasks: dict[int, "WebTask"] = {}
lock = threading.Lock()
pick_lock = threading.Lock()
# 一次只跑一個，避免同時改動相同的檔案
pool = ThreadPoolExecutor(max_workers=1)


class WebTask(Task):
    def __init__(self, tool: str, plan) -> None:
        super().__init__()
        self.plan = plan
        self.tool = tool
        self.info = {
            "name": TOOLS[tool][0], "status": "queued", "percent": 0, "count": plan.count,
            "output": str(plan.output), "done": 0, "skipped": 0, "failed": [], "failed_count": 0, "error": "",
        }

    def update(self, percent: float) -> None:
        self.info["percent"] = round(percent, 1)

    def run(self) -> None:
        with lock:
            if self.cancelled:
                return
            self.info["status"] = "running"
        try:
            result = TOOLS[self.tool][1].run(self.plan, self)
            self.info.update(done=result.done, skipped=result.skipped, failed=result.failed[:MAX_FAILED],
                             failed_count=len(result.failed))
            status = "cancelled" if self.cancelled else "done"
        except Exception as e:
            self.info["error"] = str(e)
            status = "error"
        self.plan = None
        self.info["status"] = status


def make_plan(data: dict):
    tool, opts = data.get("tool"), data.get("options")
    if tool not in TOOLS or not isinstance(opts, dict):
        raise ToolError("參數不正確")
    try:
        return tool, TOOLS[tool][1].make_plan(opts)
    except OSError as e:
        raise ToolError(f"無法讀取：{e}") from e


def preview(data: dict) -> dict:
    tool, plan = make_plan(data)
    return {
        "count": plan.count, "skipped": plan.skipped, "output": str(plan.output), "note": plan.note,
        "warnings": plan.warnings, "samples": plan.samples,
        "trial": convert_to_jpg.trial(plan) if tool == "convert" else [],
    }


def start(data: dict) -> dict:
    tool, plan = make_plan(data)
    with lock:
        task_id = len(tasks) + 1
        task = tasks[task_id] = WebTask(tool, plan)
    pool.submit(task.run)
    return {"id": task_id}


def cancel(data: dict) -> dict:
    with lock:
        task = tasks.get(data.get("id"))
        if task and task.info["status"] not in ENDED:
            task.cancel()
            if task.info["status"] == "queued":
                task.info["status"] = "cancelled"
    return {}


def open_output(data: dict) -> dict:
    task = tasks.get(data.get("id"))
    if not task:
        raise ToolError("找不到這個項目")
    path = Path(task.info["output"])
    # 影片與 GIF 開啟所在資料夾，並選取該檔案
    if path.is_file():
        subprocess.Popen(f'explorer /select,"{path}"')
    elif path.is_dir():
        os.startfile(path)
    else:
        raise ToolError("輸出位置不存在")
    return {}


def pick(data: dict) -> dict:
    kind, title, initial = data.get("kind"), data.get("title", ""), data.get("initial", "")
    if kind not in ("folder", "file", "images") or not isinstance(title, str) or not isinstance(initial, str):
        raise ToolError("參數不正確")
    if not pick_lock.acquire(blocking=False):
        raise ToolError("選擇視窗已經開啟，請查看工作列")
    try:
        folder = initial if os.path.isdir(initial) else os.path.dirname(initial)
        res = subprocess.run([sys.executable, str(WEB_DIR / "pick.py"), kind, title, folder,
                              " ".join(f"*{ext}" for ext in CONVERT_EXTS)],
                             capture_output=True, stdin=subprocess.DEVNULL)
        if res.returncode:
            raise ToolError("無法開啟選擇視窗，請直接貼上路徑")
        path = json.loads(res.stdout)
        if kind == "images":
            return {"path": [os.path.normpath(p) for p in path]}
        return {"path": os.path.normpath(path) if path else ""}
    finally:
        pick_lock.release()


def undo(_: dict) -> dict:
    with lock:
        if any(t.tool == "renumber" and t.info["status"] not in ENDED for t in tasks.values()):
            raise ToolError("編號還在進行中")
    try:
        return renumber_images.undo()
    except OSError as e:
        raise ToolError(f"檔案可能正被使用，請關閉後再復原一次：{e}") from e


def state() -> dict:
    with lock:
        items = [{"id": i, **t.info} for i, t in reversed(tasks.items())]
    return {"tasks": items, "undo": renumber_images.last_run()}


def shutdown() -> None:
    with lock:
        for task in tasks.values():
            task.cancel()
    pool.shutdown(wait=False, cancel_futures=True)


ROUTES = {
    "/api/tools/pick": pick, "/api/tools/preview": preview, "/api/tools/run": start,
    "/api/tools/cancel": cancel, "/api/tools/open": open_output, "/api/tools/undo": undo,
}
