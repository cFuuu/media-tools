# media-tools

影片下載、照片整理、影片與 GIF 工具，都在同一個本機網頁操作。Python 環境由 uv 管理，不使用 conda。

## 工作流程

1. **新電腦**：雙擊 `setup.bat`，安裝 uv、ffmpeg 與 Python 套件，完成後登出 Windows 再登入。
2. **日常使用**：雙擊 `start.bat`，在開啟的網頁操作；要停止時，在黑色視窗輸入 `exit` 再按 Enter。
3. **更新**：網站突然不能下載，或想更新 ffmpeg 時，再執行一次 `setup.bat`，確認能下載後 commit `uv.lock`。
4. **修改程式**：先用測試資料夾執行確認，再 commit；格式為 `Type: 摘要`。

| 項目 | 管理方式 |
| --- | --- |
| uv、ffmpeg | winget；若專案內有 `ffmpeg/bin/`，會優先使用該版本 |
| Python、yt-dlp、Pillow | uv（`pyproject.toml`、`uv.lock`） |
| 下載的影片 | `download/`，不進版控 |
| 上一次編號的復原紀錄 | `.state/`，不進版控 |

## 功能

選功能 → 選資料夾、圖片或影片 → 預覽 → 開始。預覽不會更動任何檔案，上次的設定只記在瀏覽器。

**影片下載**：貼上連結即下載到 `download/`，可選畫質或只要 MP3。

**照片整理**

- 轉成 JPG：可選整個資料夾，或只選一張到多張圖片；支援 JPG（含 JFIF）、PNG、WebP、HEIC、BMP、TIFF，輸出到新資料夾。原本就是 JPG 的直接複製，不重新壓縮；可調品質、尺寸、檔名規則與是否移除 GPS
- 重新編號：⚠ 直接更改原檔名，可復原上一次
- 集中圖片：把多個資料夾的圖片複製到同一處，可排除特定檔名
- 只複製新圖片：以檔名比對，只複製比對資料夾沒有的圖片

**影片與 GIF**：影片 → 照片、照片 → 影片、照片 → GIF、影片 → GIF，都只產生新檔案

複製時遇到同名檔，內容相同就跳過，不同則加上 `_2`，不會覆蓋。

## 用指令執行

在專案資料夾執行，加 `-h` 可查看所有參數：

```powershell
uv run yt-dlp "網址"
uv run python -m imageprocess.convert_to_jpg "D:\圖片" --quality 85 --max-side 2048
uv run python -m imageprocess.renumber_images "D:\圖片" --prefix 旅行_
uv run python -m imageprocess.renumber_images --undo
uv run python -m imageprocess.collect_images "D:\圖片A" "D:\圖片B" "D:\全部" --exclude plate
uv run python -m imageprocess.copy_new_images "D:\來源" "D:\已有的" "D:\新的"
uv run python -m videoprocess.video_to_images "D:\影片.mp4" --rate 2 --rate-unit sec
uv run python -m videoprocess.images_to_video "D:\圖片" --pace 2
uv run python -m videoprocess.make_gif "D:\影片.mp4" --start-time 0:10 --end-time 0:15
```
