import argparse
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import parse_args

# 將目錄底下(包含資料夾內)的所有檔案(圖檔)搬移至同一個資料夾
# 需要有照片的檔名

parser = argparse.ArgumentParser(description="只複製清單中列出的檔名")
parser.add_argument("list_file", help="清單檔，一行一個檔名")
parser.add_argument("source", help="來源資料夾（含子資料夾）")
parser.add_argument("target", help="目標資料夾")
args = parse_args(parser, "list_file", "source", "target")
log_file, source_dir, target_dir = args.list_file, args.source, args.target
if not os.path.isdir(source_dir):
    parser.error(f"找不到資料夾：{source_dir}")

# 讀取 log 檔案，取得所有檔名（移除空白與換行）
with open(log_file, 'r', encoding='utf-8') as f:
    log_filenames = [line.strip() for line in f if line.strip()]

# 為了查詢速度，將檔名列表轉成集合
log_set = set(log_filenames)

# 如果目標資料夾不存在，就建立
if not os.path.exists(target_dir):
    os.makedirs(target_dir)
    print(f"建立目標資料夾: {target_dir}")

# 遞迴遍歷來源目錄內所有檔案
for root, dirs, files in os.walk(source_dir):
    for file in files:
        # 如果檔名在 log 檔案中，就複製到目標資料夾
        if file in log_set:
            src_path = os.path.join(root, file)
            dst_path = os.path.join(target_dir, file)
            try:
                shutil.copy2(src_path, dst_path)
                print(f"成功複製: {src_path} 至 {dst_path}")
            except Exception as e:
                print(f"複製 {src_path} 時發生錯誤: {e}")
