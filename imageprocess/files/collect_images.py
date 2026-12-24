import argparse
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import parse_args


# 將資料夾內(包含底下目錄)裡面全部的照片檔，移到另一個新的資料夾

parser = argparse.ArgumentParser(description="把多層資料夾的圖片複製到同一個資料夾")
parser.add_argument("sources", nargs="+", help="一或多個來源資料夾")
parser.add_argument("target", help="目的資料夾")
args = parse_args(parser, "sources", "target")
source_dirs, target_dir = args.sources, args.target
for source in source_dirs:
    if not os.path.isdir(source):
        parser.error(f"找不到資料夾：{source}")

# 如果目的資料夾不存在，就建立它
if not os.path.exists(target_dir):
    os.makedirs(target_dir)
    print(f"建立目的資料夾: {target_dir}")

# 遞迴遍歷每個來源資料夾的所有子資料夾
for source in source_dirs:
    for root, dirs, files in os.walk(source):
        for file in files:
            # 檢查副檔名是否為常見圖片格式
            if file.lower().endswith(('.png', '.jpg', '.jpeg', '.gif')):
                src_file = os.path.join(root, file)
                dst_file = os.path.join(target_dir, file)
                try:
                    shutil.copy2(src_file, dst_file)
                    print(f"成功複製: {src_file} 至 {dst_file}")
                except Exception as e:
                    print(f"移動 {src_file} 時發生錯誤: {e}")
