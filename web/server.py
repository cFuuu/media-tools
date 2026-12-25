"""影片下載、照片與影片工具的本機網頁介面（只監聽 127.0.0.1）。"""
import json
import os
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import tools

WEB_DIR = Path(__file__).resolve().parent
ROOT = WEB_DIR.parent
OUT_DIR = ROOT / "download"
FFMPEG_DIR = ROOT / "ffmpeg" / "bin"
PORT = int(os.environ.get("YTDLP_WEB_PORT", "18765"))
BASE_URL = f"http://127.0.0.1:{PORT}"
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
MAX_BODY = 1024 * 1024

MP4 = ["--merge-output-format", "mp4", "--remux-video", "mp4"]
FORMATS = {
    "best": ["-S", "res,fps,acodec:aac", *MP4],
    # 優先選 H.264，舊裝置與內建播放器都能播
    "1080": ["-S", "res:1080,vcodec:h264,acodec:aac", *MP4],
    "720": ["-S", "res:720,vcodec:h264,acodec:aac", *MP4],
    "mp3": ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", "320K"],
}
BROWSERS = {"", "firefox", "edge", "chrome"}

jobs: dict[int, dict] = {}
procs: dict[int, subprocess.Popen] = {}
lock = threading.Lock()
pool = ThreadPoolExecutor(max_workers=2)


def build_command(job: dict) -> list[str]:
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "--encoding", "utf-8", "--color", "never", "--newline", "--progress",
        "--no-playlist", "--embed-thumbnail", "--embed-metadata",
        "--print", "before_dl:@T|%(title)s",
        "--print", "after_move:@F|%(filepath)s",
        "--progress-template",
        "download:@P|%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s",
        "--progress-template", "postprocess:@M|",
        # 檔名帶上格式，否則換畫質重抓時會被當成已下載而略過
        "-o", str(OUT_DIR / f"%(title).100s [%(id)s] {job['format']}.%(ext)s"),
        *FORMATS[job["format"]],
    ]
    if FFMPEG_DIR.is_dir():
        cmd += ["--ffmpeg-location", str(FFMPEG_DIR)]
    if job["cookies"]:
        cmd += ["--cookies-from-browser", job["cookies"]]
    # 「--」之後一律視為網址，避免被當成參數
    return [*cmd, "--", job["url"]]


def handle_line(job: dict, line: str) -> None:
    tag, _, rest = line.partition("|")
    if tag == "@P":
        percent, speed, eta = (p.strip() for p in rest.split("|"))
        try:
            job["percent"] = float(percent.rstrip("%"))
        except ValueError:
            pass
        job.update(status="downloading", speed=speed, eta=eta)
    elif tag == "@M":
        job["status"] = "processing"
    elif tag == "@T":
        job["title"] = rest
    elif tag == "@F":
        job["file"] = Path(rest).name
    elif line.startswith("ERROR:"):
        job["error"] = line.removeprefix("ERROR:").strip()


def run_job(job: dict) -> None:
    try:
        # venv 的 Scripts 放最前面，讓 yt-dlp 找得到 uv 安裝的 Deno
        env = os.environ | {
            "PYTHONUTF8": "1",
            "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""),
        }
        with lock:
            if job["status"] == "cancelled":
                return
            job["status"] = "starting"
            proc = procs[job["id"]] = subprocess.Popen(
                build_command(job), cwd=ROOT, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                encoding="utf-8", errors="replace",
            )
        for line in proc.stdout:
            with lock:
                if job["status"] != "cancelled":
                    handle_line(job, line.strip())
        code = proc.wait()
        with lock:
            if job["status"] == "cancelled":
                return
            if code == 0:
                job.update(status="done", percent=100)
            else:
                job["status"] = "error"
                job["error"] = job["error"] or f"yt-dlp 結束代碼 {code}"
    except Exception as exc:
        with lock:
            job.update(status="error", error=str(exc))
    finally:
        with lock:
            procs.pop(job["id"], None)


def kill_tree(proc: subprocess.Popen) -> None:
    # 連同 ffmpeg 等子程序一起結束
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)


def add_job(data: dict) -> dict:
    url, fmt, cookies = data.get("url"), data.get("format", "best"), data.get("cookies", "")
    if not isinstance(url, str) or fmt not in FORMATS or cookies not in BROWSERS:
        raise ValueError("參數不正確")
    url = url.strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("請提供 http 或 https 網址")
    with lock:
        job = {
            "id": len(jobs) + 1, "url": url, "format": fmt, "cookies": cookies,
            "status": "queued", "title": "", "percent": 0, "speed": "", "eta": "",
            "file": "", "error": "",
        }
        jobs[job["id"]] = job
    pool.submit(run_job, job)
    return {"id": job["id"]}


def cancel_job(data: dict) -> dict:
    with lock:
        job = jobs.get(data.get("id"))
        if not job or job["status"] in ("done", "error", "cancelled"):
            return {}
        job["status"] = "cancelled"
        proc = procs.get(job["id"])
    if proc:
        kill_tree(proc)
    return {}


def open_folder(_: dict) -> dict:
    os.startfile(OUT_DIR)
    return {}


ROUTES = {"/api/download": add_job, "/api/cancel": cancel_job, "/api/open": open_folder,
          **tools.ROUTES}


class Handler(BaseHTTPRequestHandler):
    # 使用長連線，避免 Windows 上回應後立刻斷線造成 connection reset
    protocol_version = "HTTP/1.1"

    def reply(self, status: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def reply_json(self, status: int, data) -> None:
        self.reply(status, json.dumps(data, ensure_ascii=False).encode())

    def do_GET(self) -> None:
        # 檢查 Host，防止 DNS rebinding
        if self.headers.get("Host") not in ALLOWED_HOSTS:
            return self.reply_json(403, {"error": "forbidden"})
        if self.path == "/":
            return self.reply(200, (WEB_DIR / "index.html").read_bytes(), "text/html")
        if self.path == "/api/jobs":
            with lock:
                body = {"app": "yt-dlp-web", "jobs": [dict(j) for j in reversed(jobs.values())]}
            return self.reply_json(200, body)
        if self.path == "/api/tools/state":
            return self.reply_json(200, tools.state())
        self.reply_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_BODY:
            self.close_connection = True
            return self.reply_json(413, {"error": "內容過長"})
        # 先讀完內容再回應，否則殘留資料會干擾同一條連線
        body = self.rfile.read(length)
        # 自訂標頭會讓跨站請求被瀏覽器的 CORS 擋下，防止其他網站偷偷觸發下載
        if self.headers.get("Host") not in ALLOWED_HOSTS or self.headers.get("X-App") != "yt-dlp-web":
            return self.reply_json(403, {"error": "forbidden"})
        route = ROUTES.get(self.path)
        if not route:
            return self.reply_json(404, {"error": "not found"})
        try:
            data = json.loads(body or b"{}")
            if not isinstance(data, dict):
                raise ValueError("參數不正確")
            self.reply_json(200, route(data))
        except (ValueError, TypeError) as exc:
            self.reply_json(400, {"error": str(exc)})

    def log_message(self, *args) -> None:
        pass


class Server(ThreadingHTTPServer):
    # Windows 上若允許重複使用位址，兩個程式會同時綁到同一個 port
    allow_reuse_address = False
    daemon_threads = True


def already_running() -> bool:
    try:
        with urllib.request.urlopen(f"{BASE_URL}/api/jobs", timeout=3) as res:
            return json.load(res).get("app") == "yt-dlp-web"
    except (OSError, ValueError, AttributeError):
        return False


def wait_exit(server: Server) -> None:
    """在黑色視窗輸入 exit 就停止；沒有輸入來源時直接結束等待，伺服器照常執行。"""
    for line in sys.stdin or ():
        if line.strip().lower() == "exit":
            print("正在停止…", flush=True)
            server.shutdown()
            return
        if line.strip():
            print("輸入 exit 再按 Enter 可停止。", flush=True)


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    show = "--no-browser" not in sys.argv
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        if already_running():
            print(f"已經在執行中：{BASE_URL}")
            if show:
                webbrowser.open(BASE_URL)
            return
        sys.exit(f"Port {PORT} 被其他程式占用，可用環境變數 YTDLP_WEB_PORT 換一個。")
    print(f"介面網址：{BASE_URL}\n下載位置：{OUT_DIR}\n輸入 exit 再按 Enter 可停止。", flush=True)
    if show:
        webbrowser.open(BASE_URL)
    threading.Thread(target=wait_exit, args=(server,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        tools.shutdown()
        with lock:
            running = list(procs.values())
        for proc in running:
            kill_tree(proc)


if __name__ == "__main__":
    main()
