# media-tools

影片下載網頁介面，以及圖片處理腳本。Python 環境由 uv 管理，不使用 conda。

## 工作流程

1. **新電腦**：雙擊 `setup.bat`，安裝 uv、ffmpeg 與 Python 套件，完成後重新開啟終端機。
2. **日常使用**：下載影片用 `start.bat`；處理圖片見下方「圖片處理」，⚠ 腳本先備份再執行。
3. **更新**：網站突然不能下載，或想更新 ffmpeg 時，再執行一次 `setup.bat`，確認能下載後 commit `uv.lock`。
4. **修改程式**：先用測試資料夾執行確認，再 commit；格式為 `Type: 摘要`。

| 項目 | 管理方式 |
| --- | --- |
| uv、ffmpeg | winget |
| Python、yt-dlp、Pillow | uv（`pyproject.toml`、`uv.lock`） |
| 下載的影片 | `download/`，不進版控 |

## 影片下載

雙擊 `start.bat`，在開啟的網頁貼上連結。檔案存到 `download/`，關閉黑色視窗即停止。

- 用指令下載：`uv run yt-dlp "網址"`
- 只更新 yt-dlp：`uv sync --group image --upgrade-package yt-dlp`
- 合併與轉檔使用 winget 安裝的 ffmpeg（`Gyan.FFmpeg`）；若專案內有 `ffmpeg/bin/`，會優先使用該版本

## 圖片處理

資料夾路徑直接接在指令後面，路徑含空白時要加引號；加 `-h` 可查看用法：

```powershell
uv run --group image python imageprocess\convert\convert_folder_to_jpg.py "D:\圖片"
```

常用路徑可寫在 `config.toml`（把 `config.example.toml` 複製一份並改名），之後不接路徑就會套用。此檔不進版控，個人路徑不會被 commit。

### `convert/`：轉檔與改名

標示 ⚠ 的腳本成功後會刪除原始檔或改掉原檔名，執行前請先備份。

- ⚠ `convert_webp_to_jpg.py 資料夾`：把資料夾內（含子資料夾）的 WebP 轉成 JPG 並編號，不覆蓋既有圖片
- ⚠ `convert_folder_to_jpg.py 資料夾`：把單一資料夾的圖片轉成 JPG 並編號；任何一張失敗就整個資料夾不變更
  - 加 `--subfolders`：改為逐一處理第一層的每個子資料夾
- ⚠ `rename_images.py 資料夾`：將 `.jpg`（含子資料夾）依序編號
  - 加 `--delete-others`：一併刪除所有非 `.jpg` 檔
- `export_ios_jpg.py 來源 輸出`：重新轉存成 iPhone 相容的 JPG

### `files/`：複製與歸檔

目的資料夾若有同名檔會被覆蓋。

- `collect_images.py 來源... 目的`：把多層資料夾的圖片複製到同一個資料夾
- `copy_listed_images.py 清單檔 來源 目的`：只複製清單中列出的檔名
- `copy_new_images.py 來源 比對 目的`：只複製比對資料夾中沒有的檔案
- `copy_images_from_log.py 紀錄檔 來源 原基底 新基底`：依搬移紀錄重建分類資料夾
