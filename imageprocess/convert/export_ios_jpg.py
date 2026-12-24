import argparse
import os
import re
import sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import parse_args

parser = argparse.ArgumentParser(description="重新轉存成 iPhone 相容的 JPG")
parser.add_argument("source", help="來源資料夾（含子資料夾）")
parser.add_argument("output", help="輸出資料夾")
args = parse_args(parser, "source", "output")
source_root, output_root = args.source, args.output
if not os.path.isdir(source_root):
    parser.error(f"找不到資料夾：{source_root}")

# 支援的圖檔副檔名
supported_exts = [".jpg", ".jpeg", ".png", ".webp", ".jfif", ".bmp"]

# 自然排序 key：讓圖檔順序好看
def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]

# 超乾淨 JPG 轉換函式（iPhone 全面兼容）
def convert_clean_jpg(input_path, output_path):
    try:
        with Image.open(input_path) as img:
            img = img.convert("RGB")
            img.save(output_path, "JPEG", quality=95, optimize=True, progressive=False)
        return True
    except Exception as e:
        print(f"❌ 無法轉換：{input_path}，錯誤：{e}")
        return False

# 遞迴處理所有子資料夾
for dirpath, _, filenames in os.walk(source_root):
    image_files = [f for f in filenames if os.path.splitext(f)[1].lower() in supported_exts]
    image_files.sort(key=natural_sort_key)

    if not image_files:
        continue

    # 計算對應輸出路徑（保留結構）
    relative_path = os.path.relpath(dirpath, source_root)
    output_folder = os.path.join(output_root, relative_path)
    os.makedirs(output_folder, exist_ok=True)

    # 對該資料夾內每張圖重新轉存乾淨 .jpg
    for index, filename in enumerate(image_files, start=1):
        src_path = os.path.join(dirpath, filename)
        new_filename = f"{str(index).zfill(4)}.jpg"
        dst_path = os.path.join(output_folder, new_filename)

        success = convert_clean_jpg(src_path, dst_path)
        if success:
            print(f"✅ 轉換完成：{src_path} ➜ {dst_path}")

print("\n🎉 圖片全數轉換完成！你可以安心丟進 iPhone 了 🍎📱")
print("📁 請查看輸出資料夾：", output_root)
