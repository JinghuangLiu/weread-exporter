"""微信读书导出工具 · 本地 Web 服务。

启动：python -m uvicorn webapp:app --host 127.0.0.1 --port 8080
或双击项目根目录下的「启动网站.bat」。
"""

import asyncio
import logging
import os
import re
import sys
import threading
import uuid
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from weread_exporter.__main__ import patch_windows

patch_windows()  # 加载项目自带 cairo/pango DLL

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from weread_exporter import utils
from weread_exporter.export import WeReadExporter
from weread_exporter.webpage import WeReadWebPage

OUTPUT_DIR = ROOT / "output"
CACHE_DIR = ROOT / "cache"
WEBUI_DIR = ROOT / "webui"
for d in (OUTPUT_DIR, CACHE_DIR):
    d.mkdir(exist_ok=True)

app = FastAPI(title="微信读书导出")
app.mount("/static", StaticFiles(directory=str(WEBUI_DIR)), name="static")

TASKS: Dict[str, dict] = {}
VALID_FORMATS = {"txt", "pdf", "epub", "mobi"}


class ExportRequest(BaseModel):
    book: str
    formats: List[str] = ["txt"]
    force_login: bool = False
    load_timeout: int = 60
    load_interval: int = 5


def parse_book_id(text: str) -> str:
    """从阅读器/详情页链接或纯 ID 中提取 book_id。"""
    text = text.strip()
    match = re.search(r"/web/(?:reader|bookDetail)/([^/?#]+)", text)
    if match:
        raw = match.group(1)
        if "k" in raw:  # /web/reader/<book_id>k<chapter_hash>
            return raw.split("k", 1)[0]
        return raw
    if "/" in text:
        raise ValueError("无法识别的链接，请粘贴微信读书详情页或阅读器地址")
    return text


class TaskLogHandler(logging.Handler):
    def __init__(self, task: dict) -> None:
        super().__init__()
        self.task = task

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        # 过滤掉高频的页面 console 日志，保留关键进度
        if "[Console]" in message:
            return
        self.task["logs"].append("[%s] %s" % (record.levelname, message))
        if len(self.task["logs"]) > 400:
            self.task["logs"] = self.task["logs"][-300:]
        match = re.search(r"Check chapter (\d+)/(\d+)", message)
        if match:
            current, total = int(match.group(1)), int(match.group(2))
            self.task["progress"] = min(90, int(current / total * 80))
            self.task["stage"] = "抓取章节 %d/%d" % (current, total)
        elif "Replace image" in message:
            self.task["stage"] = "下载图片"
            self.task["progress"] = 85
        elif "Save file" in message:
            self.task["progress"] = 95


async def do_export(task_id: str, req: ExportRequest) -> None:
    task = TASKS[task_id]
    handler = TaskLogHandler(task)
    logging.root.addHandler(handler)
    page = None
    try:
        book_id = parse_book_id(req.book)
        task["book_id"] = book_id
        task["stage"] = "启动浏览器"

        # Chrome 不在 PATH 时补上
        chrome_dir = r"C:\Program Files\Google\Chrome\Application"
        if chrome_dir not in os.environ.get("PATH", ""):
            os.environ["PATH"] += ";" + chrome_dir

        os.environ.setdefault("PYTHONIOENCODING", "utf-8")
        page = WeReadWebPage(
            book_id,
            cookie_path=str(CACHE_DIR / "cookie.txt"),
            webcache_path=str(CACHE_DIR),
        )
        await page.launch(headless=False, force_login=req.force_login)

        task["stage"] = "抓取章节"
        exporter = WeReadExporter(page, str(CACHE_DIR / book_id))
        await exporter.export_markdown(req.load_timeout, req.load_interval)
        await page.close()
        page = None

        task["stage"] = "预处理图片"
        task["progress"] = 82
        await exporter.pre_process_markdown()

        title = utils.format_filename(await exporter.get_book_title())
        task["title"] = title
        task["stage"] = "生成文件"
        files = []
        for fmt in req.formats:
            fmt = fmt.lower()
            if fmt not in VALID_FORMATS:
                continue
            if fmt == "mobi" and sys.platform != "linux":
                task["logs"].append("[WARN] mobi 仅支持 Linux，已跳过")
                continue
            path = OUTPUT_DIR / ("%s.%s" % (title, fmt))
            if fmt == "txt":
                if path.exists():
                    path.unlink()
                await exporter.markdown_to_txt(str(path))
            elif fmt == "pdf":
                await exporter.markdown_to_pdf(
                    str(path),
                    image_format="png" if sys.platform == "win32" else "jpg",
                )
            elif fmt == "epub":
                await exporter.markdown_to_epub(str(path))
            elif fmt == "mobi":
                await exporter.epub_to_mobi(
                    str(OUTPUT_DIR / (title + ".epub")), str(path)
                )
            if path.exists():
                files.append(path.name)
                task["logs"].append("[INFO] 已生成 %s" % path.name)

        task["files"] = files
        task["stage"] = "完成"
        task["progress"] = 100
        task["status"] = "done"
    except Exception as ex:
        logging.exception("导出失败")
        task["status"] = "error"
        task["error"] = str(ex)
        task["stage"] = "失败"
    finally:
        if page is not None:
            try:
                await page.close()
            except Exception:
                pass
        logging.root.removeHandler(handler)


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    return HTMLResponse((WEBUI_DIR / "index.html").read_text(encoding="utf-8"))


@app.post("/api/export")
async def start_export(req: ExportRequest) -> dict:
    if not req.formats:
        raise HTTPException(status_code=400, detail="请至少选择一种格式")
    invalid = [f for f in req.formats if f not in VALID_FORMATS]
    if invalid:
        raise HTTPException(status_code=400, detail="不支持的格式: %s" % invalid)
    running = [t for t in TASKS.values() if t["status"] == "running"]
    if running:
        raise HTTPException(status_code=409, detail="已有导出任务正在运行，请等待完成")

    task_id = uuid.uuid4().hex[:12]
    task = {
        "id": task_id,
        "status": "running",
        "progress": 0,
        "stage": "准备中",
        "logs": [],
        "files": [],
        "error": "",
        "book_id": "",
        "title": "",
    }
    TASKS[task_id] = task
    asyncio.create_task(do_export(task_id, req))
    return {"task_id": task_id}


@app.get("/api/tasks/{task_id}")
async def get_task(task_id: str) -> dict:
    task = TASKS.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


@app.get("/api/download/{filename}")
async def download(filename: str) -> FileResponse:
    path = OUTPUT_DIR / filename
    if not path.is_file() or path.parent != OUTPUT_DIR:
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(str(path), filename=filename)


def open_browser() -> None:
    import webbrowser

    webbrowser.open("http://127.0.0.1:8080/")


if __name__ == "__main__":
    import uvicorn

    threading.Timer(1.5, open_browser).start()
    uvicorn.run(app, host="127.0.0.1", port=8080)
