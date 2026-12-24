import argparse
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import parse_args

parser = argparse.ArgumentParser(description="依搬移紀錄重建分類資料夾")
parser.add_argument("log_file", help="搬移紀錄檔")
parser.add_argument("source", help="存放未分類圖片的資料夾")
parser.add_argument("old_base", help="紀錄中原本的基底資料夾")
parser.add_argument("new_base", help="新的基底資料夾")
args = parse_args(parser, "log_file", "source", "old_base", "new_base")
log_file, unsorted_dir = args.log_file, args.source
old_base, new_base = args.old_base, args.new_base

with open(log_file, 'r', encoding='utf-8') as f:
    lines = f.readlines()

for line in lines:
    line = line.strip()
    # 僅處理以 "成功移動:" 開頭的行
    if line.startswith("成功移動:"):
        # 取得 log 中指定的路徑字串
        content = line[len("成功移動:"):].strip()
        # 如果內容中有 " 至 " 則只取前面那段正確的路徑
        if " 至 " in content:
            content = content.split(" 至 ")[0].strip()
        # 這裡的 dest_path_old 為原本 log 中的完整路徑
        dest_path_old = content  # 例如：C:\pool\Small\Audi\20250225_13-02-23.984.jpg
        file_name = os.path.basename(dest_path_old)
        src_path = os.path.join(unsorted_dir, file_name)
        
        # 計算從原始基底資料夾（pool）開始的相對路徑，
        # 例如：Small\Audi\20250225_13-02-23.984.jpg
        relative_path = os.path.relpath(dest_path_old, old_base)
        # 將相對路徑接到新的基底資料夾上，形成新的完整路徑
        new_dest_path = os.path.join(new_base, relative_path)
        
        target_folder = os.path.dirname(new_dest_path)
        if not os.path.exists(target_folder):
            os.makedirs(target_folder)
            print(f"建立資料夾: {target_folder}")
        if os.path.exists(src_path):
            shutil.copy2(src_path, new_dest_path)  # 如要搬移請改用 shutil.move
            print(f"成功複製: {src_path} 至 {new_dest_path}")
        else:
            print(f"未在來源資料夾找到檔案: {src_path}")
    else:
        print("忽略非搬移紀錄:", line)
