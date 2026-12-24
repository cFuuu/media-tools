"""圖片腳本共用：命令列沒給路徑時，改用專案根目錄的 config.toml。"""
import sys
import tomllib
from pathlib import Path

CONFIG_FILE = Path(__file__).resolve().parents[1] / "config.toml"


def parse_args(parser, *names):
    """names 為路徑參數名稱，順序須與 parser 相同；命令列有給路徑就不讀設定檔。"""
    argv = sys.argv[1:]
    has_path = any(not arg.startswith("-") for arg in argv)
    if has_path or "-h" in argv or "--help" in argv or not CONFIG_FILE.is_file():
        return parser.parse_args(argv)

    script = Path(sys.argv[0]).stem
    try:
        # utf-8-sig 可相容記事本存檔時加上的 BOM
        section = tomllib.loads(CONFIG_FILE.read_text(encoding="utf-8-sig")).get(script, {})
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        parser.error(f"config.toml 格式錯誤（路徑請用單引號包住）：{e}")
    missing = [name for name in names if not section.get(name)]
    if missing:
        parser.error(f"請在命令列指定路徑，或在 config.toml 的 [{script}] 填寫：{', '.join(missing)}")

    print(f"使用 config.toml 的 [{script}]")
    for name in names:
        value = section[name]
        print(f"  {name}: {value}")
        argv += value if isinstance(value, list) else [value]
    return parser.parse_args(argv)
