import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import parse_args

parser = argparse.ArgumentParser(description="將資料夾內（含子資料夾）的 .jpg 依序編號")
parser.add_argument("folder", help="圖片資料夾")
parser.add_argument("--delete-others", action="store_true", help="一併刪除所有非 .jpg 檔")
args = parse_args(parser, "folder")
if not os.path.isdir(args.folder):
    parser.error(f"找不到資料夾：{args.folder}")

jpg_files = []
other_files = []
for root, dirs, files in os.walk(args.folder):
    for file in files:
        target = jpg_files if file.lower().endswith(".jpg") else other_files
        target.append(os.path.join(root, file))

# 先全部改成暫存檔名再編號，避免新檔名覆蓋尚未處理的檔案
# os.rename 在 Windows 上遇到同名檔會報錯，不會覆蓋
pad_length = len(str(len(jpg_files)))
temp_files = []
for index, path in enumerate(jpg_files, start=1):
    temp_path = os.path.join(os.path.dirname(path), f"__tmp_rename_{index}.jpg")
    os.rename(path, temp_path)
    temp_files.append(temp_path)
for index, temp_path in enumerate(temp_files, start=1):
    new_filename = f"{str(index).zfill(pad_length)}.jpg"
    os.rename(temp_path, os.path.join(os.path.dirname(temp_path), new_filename))

if args.delete_others:
    for path in other_files:
        os.remove(path)
    print(f"已刪除 {len(other_files)} 個非 .jpg 檔")

print(f"檔案已完成重新命名，共 {len(jpg_files)} 張")
