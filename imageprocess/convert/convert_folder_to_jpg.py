import argparse
import os
import re
import shutil
import sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import parse_args

supported_exts = [".jpg", ".jpeg", ".png", ".webp"]

# 🔢 自然排序 key（避免 10.jpg 被排在 2.jpg 前面）
def natural_sort_key(s):
    return [int(text) if text.isdigit() else text.lower()
            for text in re.split(r'(\d+)', s)]

def process_folder(folder_path):
    """全部轉檔成功才取代原始檔；任何一張失敗，整個資料夾維持原狀。"""
    print(f"\n📁 處理資料夾：{folder_path}")
    image_files = [
        f for f in os.listdir(folder_path)
        if os.path.splitext(f)[1].lower() in supported_exts
        and os.path.isfile(os.path.join(folder_path, f))
    ]
    image_files.sort(key=natural_sort_key)
    if not image_files:
        print("沒有可處理的圖片，略過")
        return True

    temp_folder = os.path.join(folder_path, "__temp_convert")
    if os.path.exists(temp_folder):
        print(f"❌ 上次執行可能中斷，請先檢查並移走：{temp_folder}")
        return False
    new_folder = os.path.join(temp_folder, "new")
    old_folder = os.path.join(temp_folder, "original")
    os.makedirs(new_folder)
    os.makedirs(old_folder)

    # 🎨 先全部轉到暫存資料夾
    new_files = []
    failed = False
    for index, filename in enumerate(image_files, start=1):
        new_filename = f"{str(index).zfill(4)}.jpg"
        try:
            with Image.open(os.path.join(folder_path, filename)) as img:
                img.convert("RGB").save(os.path.join(new_folder, new_filename), "JPEG")
            new_files.append(new_filename)
        except Exception as e:
            failed = True
            print(f"❌ 轉換失敗：{filename}，錯誤：{e}")
    if failed:
        shutil.rmtree(temp_folder)
        print("⚠ 有圖片轉換失敗，此資料夾未做任何變更")
        return False

    # 📦 原始檔先移到暫存資料夾，新檔全部就位後才刪除
    moved = []
    try:
        for filename in image_files:
            os.rename(os.path.join(folder_path, filename), os.path.join(old_folder, filename))
            moved.append(filename)
    except OSError as e:
        for filename in moved:
            os.rename(os.path.join(old_folder, filename), os.path.join(folder_path, filename))
        shutil.rmtree(temp_folder)
        print(f"❌ 檔案可能正被使用，已還原：{e}")
        return False
    for filename in new_files:
        os.rename(os.path.join(new_folder, filename), os.path.join(folder_path, filename))
    shutil.rmtree(temp_folder)
    print(f"🌟 完成！共 {len(new_files)} 張")
    return True

def main():
    parser = argparse.ArgumentParser(description="把資料夾的圖片轉成 JPG 並編號，成功後刪除原始檔")
    parser.add_argument("folder", help="圖片資料夾")
    parser.add_argument("--subfolders", action="store_true",
                        help="改為逐一處理底下第一層的每個子資料夾")
    args = parse_args(parser, "folder")
    if not os.path.isdir(args.folder):
        parser.error(f"找不到資料夾：{args.folder}")

    folders = [args.folder]
    if args.subfolders:
        folders = [entry.path for entry in os.scandir(args.folder) if entry.is_dir()]
    results = [process_folder(folder) for folder in folders]
    if not all(results):
        raise SystemExit(f"\n{results.count(False)} 個資料夾未完成，請查看上方訊息")

if __name__ == "__main__":
    main()
