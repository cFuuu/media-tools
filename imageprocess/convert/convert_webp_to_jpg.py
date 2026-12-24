import argparse
import os
import sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import parse_args

parser = argparse.ArgumentParser(description="把 WebP 轉成 JPG 並編號，成功後刪除原始檔")
parser.add_argument("folder", help="圖片資料夾（含子資料夾）")
folder_path = parse_args(parser, "folder").folder
if not os.path.isdir(folder_path):
    parser.error(f"找不到資料夾：{folder_path}")
new_name = 1

# 取得所有 webp 檔案
webp_files = []
for root, dirs, files in os.walk(folder_path):
    for file in files:
        if file.lower().endswith(".webp"):
            webp_files.append(os.path.join(root, file))

# 計算補幾位數
pad_length = len(str(len(webp_files)))

# 開始轉檔與重新命名
for file_path in webp_files:
    try:
        img = Image.open(file_path).convert("RGB")
        # 跳過已存在的檔名，避免覆蓋既有圖片
        while True:
            new_filename = f"{str(new_name).zfill(pad_length)}.jpg"
            new_filepath = os.path.join(os.path.dirname(file_path), new_filename)
            if not os.path.exists(new_filepath):
                break
            new_name += 1
        img.save(new_filepath, "JPEG")
        os.remove(file_path)  # 刪除原本的 webp 檔
        new_name += 1
    except Exception as e:
        print(f"轉換失敗：{file_path}，錯誤：{e}")

print("WebP 檔案已成功轉成 JPG 並重新命名。")
