"""照片與影片工具共用：參數檢查、檔案清單、圖片讀取與指令列執行。"""
import filecmp
import os
import re
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

register_heif_opener()

# 可轉檔的格式；GIF 只能複製與編號，不轉檔以免動畫只剩一格
FORMATS = {
    "jpg": (".jpg", ".jpeg", ".jfif"),
    "png": (".png",),
    "webp": (".webp",),
    "heic": (".heic", ".heif"),
    "bmp": (".bmp",),
    "tiff": (".tif", ".tiff"),
}
CONVERT_EXTS = tuple(ext for exts in FORMATS.values() for ext in exts)
IMAGE_EXTS = (*CONVERT_EXTS, ".gif")


class ToolError(ValueError):
    """可以直接顯示給使用者的錯誤。"""


class Task:
    """執行中的進度與取消狀態；網頁會繼承並改寫 update。"""

    def __init__(self) -> None:
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def update(self, percent: float) -> None:
        pass


@dataclass
class Plan:
    """預覽與執行共用的工作內容；建立時不會更動任何檔案。"""
    opts: dict
    output: Path
    items: list[tuple[Path, Path]] = field(default_factory=list)
    skipped: int = 0
    count: int = 0
    note: str = ""
    warnings: list[str] = field(default_factory=list)
    samples: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class Result:
    done: int = 0
    skipped: int = 0
    failed: list[str] = field(default_factory=list)


# ---------- 參數 ----------

def number(opts: dict, key: str, default: float, low: float, high: float, label: str) -> float:
    value = opts.get(key)
    if value in (None, ""):
        return default
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ToolError(f"{label}必須是數字") from None
    if not low <= value <= high:
        raise ToolError(f"{label}必須介於 {low:g} 到 {high:g}")
    return value


def integer(opts: dict, key: str, default: int, low: int, high: int, label: str) -> int:
    value = number(opts, key, default, low, high, label)
    if value != int(value):
        raise ToolError(f"{label}必須是整數")
    return int(value)


def choice(opts: dict, key: str, default: str, allowed, label: str) -> str:
    value = opts.get(key) or default
    if value not in allowed:
        raise ToolError(f"{label}不正確")
    return value


def read_path(opts: dict, key: str, label: str) -> Path:
    value = opts.get(key)
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ToolError(f"請選擇{label}")
    # 從檔案總管「複製路徑」貼上時會帶引號
    path = Path(str(value).strip().strip('"'))
    if not path.is_absolute():
        path = Path.cwd() / path
    return Path(os.path.normpath(path))


def read_folder(opts: dict, key: str, label: str) -> Path:
    path = read_path(opts, key, label)
    if not path.is_dir():
        raise ToolError(f"找不到{label}：{path}")
    return path


def read_file(opts: dict, key: str, label: str) -> Path:
    path = read_path(opts, key, label)
    if not path.is_file():
        raise ToolError(f"找不到{label}：{path}")
    return path


def read_prefix(opts: dict) -> str:
    prefix = opts.get("prefix") or ""
    if not isinstance(prefix, str) or re.search(r'[<>:"/\\|?*\x00-\x1f]', prefix):
        raise ToolError('前綴不能包含 < > : " / \\ | ? *')
    return prefix


# ---------- 檔案 ----------

def natural_key(text) -> list:
    """自然排序：2 排在 10 前面。"""
    return [(0, int(part), "") if part.isdecimal() else (1, 0, part.lower())
            for part in re.split(r"(\d+)", str(text)) if part]


def is_inside(path: Path, folder: Path) -> bool:
    a, b = os.path.normcase(path), os.path.normcase(folder)
    return a == b or a.startswith(b.rstrip("\\/") + os.sep)


def list_images(folder: Path, opts: dict, exts=IMAGE_EXTS, skip: Path | None = None) -> list[Path]:
    """依自然排序列出圖片；skip 用來避開位在來源裡面的輸出資料夾。"""
    exclude = opts.get("exclude") or ""
    if not isinstance(exclude, str):
        raise ToolError("排除檔名必須是文字")
    words = [w.strip().lower() for w in re.split("[,，]", exclude) if w.strip()]
    found = []
    for root, dirs, files in os.walk(folder):
        root = Path(root)
        dirs[:] = sorted(
            (d for d in dirs if not d.startswith("$") and not (skip and is_inside(root / d, skip))),
            key=natural_key) if opts.get("recursive", True) else []
        for name in sorted(files, key=natural_key):
            if name.lower().endswith(tuple(exts)) and not any(w in name.lower() for w in words):
                found.append(root / name)
    return found


def fresh_path(path: Path) -> Path:
    """路徑已存在時加上 _2、_3…，確保不覆蓋既有檔案。"""
    result, n = path, 2
    while result.exists():
        result = path.with_name(f"{path.stem}_{n}{path.suffix}" if path.suffix else f"{path.name}_{n}")
        n += 1
    return result


def fresh_folder(source: Path, suffix: str) -> Path:
    """在來源旁邊取一個新的資料夾名稱；磁碟根目錄沒有「旁邊」，改放在裡面。"""
    base = source.with_name(source.name + suffix) if source.name else source / suffix.strip("_")
    result, n = base, 2
    while result.exists():
        result = base.with_name(f"{base.name}_{n}")
        n += 1
    return result


def plan_copies(files: list[Path], target: Path) -> tuple[list[tuple[Path, Path]], int]:
    """同名檔內容相同就跳過，內容不同才加上 _2。"""
    items, skipped, planned = [], 0, {}
    for src in files:
        n = 1
        while True:
            dst = target / (src.name if n == 1 else f"{src.stem}_{n}{src.suffix}")
            existing = planned.get(dst.name.lower()) or (dst if dst.exists() else None)
            if existing is None:
                planned[dst.name.lower()] = src
                items.append((src, dst))
                break
            if existing.is_file() and filecmp.cmp(existing, src, shallow=False):
                skipped += 1
                break
            n += 1
    return items, skipped


def reason(error: Exception) -> str:
    if isinstance(error, UnidentifiedImageError):
        return "檔案損壞或不是支援的圖片"
    return str(error)


def run_items(plan: Plan, task: Task, action) -> Result:
    """逐一處理；單一檔案失敗只記錄，不影響其他檔案。"""
    result = Result(skipped=plan.skipped)
    for index, (src, dst) in enumerate(plan.items, start=1):
        if task.cancelled:
            break
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                raise FileExistsError("目的地已有同名檔")
            action(src, dst)
            result.done += 1
        except Exception as e:
            result.failed.append(f"{src.name}：{reason(e)}")
        task.update(index / len(plan.items) * 100)
    return result


def name_samples(items, source: Path, output: Path, limit: int = 8) -> list[tuple[str, str]]:
    def short(path, base):
        return str(path.relative_to(base)) if is_inside(path, base) else path.name
    return [(short(a, source), short(b, output)) for a, b in items[:limit]]


# ---------- 圖片 ----------

def load_rgb(path: Path, background: str = "#ffffff"):
    """讀成轉正後的 RGB；回傳圖片、EXIF 與色彩描述檔。"""
    with Image.open(path) as im:
        icc = im.info.get("icc_profile") if im.mode in ("RGB", "RGBA", "P") else None
        im = ImageOps.exif_transpose(im)
        exif = im.getexif()
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            rgba = im.convert("RGBA")
            rgb = Image.new("RGB", im.size, background)
            rgb.paste(rgba, mask=rgba.getchannel("A"))
        elif im.mode.startswith("I"):
            # 16 位元灰階直接轉換會整片變白，先縮到 8 位元
            rgb = im.convert("I").point(lambda v: v * (1 / 256)).convert("L").convert("RGB")
        else:
            rgb = im.convert("RGB")
        return rgb, exif, icc


# ---------- 指令列 ----------

def add_common_args(parser) -> None:
    parser.add_argument("--no-recursive", dest="recursive", action="store_false", help="不處理子資料夾")
    parser.add_argument("--exclude", default="", help="排除檔名包含的文字，多個用逗號分隔")


def run_cli(parser, make_plan, run) -> None:
    sys.stdout.reconfigure(errors="replace")
    try:
        plan = make_plan(vars(parser.parse_args()))
        print(f"數量：{plan.count}　輸出：{plan.output}")
        for line in filter(None, [plan.note, *plan.warnings]):
            print(line)
        result = run(plan, Task())
    except (ToolError, OSError) as e:
        sys.exit(f"錯誤：{e}")
    print(f"完成 {result.done}，跳過 {result.skipped}，失敗 {len(result.failed)}")
    for line in result.failed:
        print(f"  {line}")
    if result.failed:
        sys.exit(1)
