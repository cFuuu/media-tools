"""開啟 Windows 原生的選擇視窗，把選到的路徑以 JSON 印出；選圖片時可多選，印出清單。"""
import ctypes
import json
import sys
import tkinter as tk
from tkinter import filedialog

kind, title, initial, image_types = sys.argv[1:5]
# 宣告支援高 DPI（Per-Monitor V2），否則螢幕縮放超過 100% 時視窗會被放大而模糊；須在建立視窗前呼叫
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
root = tk.Tk()
root.withdraw()
# 從瀏覽器觸發時，確保視窗不會被蓋在後面
root.attributes("-topmost", True)
root.update()
if kind == "folder":
    path = filedialog.askdirectory(parent=root, title=title, initialdir=initial or None)
elif kind == "images":
    path = list(filedialog.askopenfilenames(parent=root, title=title, initialdir=initial or None,
                                            filetypes=[("圖片", image_types)]))
else:
    videos = "*.mp4 *.mov *.mkv *.webm *.avi *.m4v *.wmv *.flv *.ts *.mts *.3gp"
    path = filedialog.askopenfilename(parent=root, title=title, initialdir=initial or None,
                                      filetypes=[("影片", videos), ("所有檔案", "*.*")])
print(json.dumps(path or ""))
