import argparse
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import parse_args

# 要從database(dir)內複製檔案到新資料夾，濾除掉Dir內已包含的檔案

parser = argparse.ArgumentParser(description="只複製比對資料夾中沒有的檔案")
parser.add_argument("source", help="來源資料夾")
parser.add_argument("check", help="用來檢查重複的資料夾")
parser.add_argument("target", help="目的資料夾")
args = parse_args(parser, "source", "check", "target")
source_dir, check_dir, dest_dir = args.source, args.check, args.target
for folder in (source_dir, check_dir):
    if not os.path.isdir(folder):
        parser.error(f"找不到資料夾：{folder}")

# 如果目的資料夾不存在，就建立
if not os.path.exists(dest_dir):
    os.makedirs(dest_dir)
    print(f"建立目的資料夾: {dest_dir}")

# 讀取檢查資料夾內所有檔案名稱，轉成集合以便查詢
roi_files = set(os.listdir(check_dir))
print(f"檢查到 {len(roi_files)} 個檔案在 roi_pool 資料夾中")

# 讀取來源資料夾內所有檔案，逐一檢查是否重複
source_files = os.listdir(source_dir)
for file in source_files:
    if file in roi_files:
        print(f"檔案 {file} 重複，跳過複製")
        continue
    src_path = os.path.join(source_dir, file)
    dst_path = os.path.join(dest_dir, file)
    try:
        shutil.copy2(src_path, dst_path)
        print(f"成功複製: {file}")
    except Exception as e:
        print(f"複製 {file} 時發生錯誤: {e}")
