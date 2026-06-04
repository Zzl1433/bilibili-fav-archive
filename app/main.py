from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import db
from .config import ensure_data_dirs, load_config
from .download_service import DownloadService
from .scheduler import SyncScheduler
from .sync_service import SyncService


config = load_config()
ensure_data_dirs(config)
db.init_db(config.db_path)
sync_service = SyncService(config)
downloader = DownloadService(config)
scheduler = SyncScheduler(sync_service, config.sync.interval_minutes)
static_dir = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="Bilibili Favorites Archive", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=static_dir), name="static")
app.mount("/media", StaticFiles(directory=config.storage.data_dir), name="media")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(static_dir / "index.html")


@app.get("/api/status")
def status() -> dict[str, Any]:
    return {
        "scheduler": scheduler.status(),
        "data_dir": str(config.storage.data_dir),
        "auto_download": config.sync.auto_download,
        "cookie_configured": bool(config.bilibili.cookie and "请替换" not in config.bilibili.cookie),
        "user_id_configured": bool(config.bilibili.user_id and "请替换" not in config.bilibili.user_id),
    }


@app.post("/api/sync")
async def sync_now(auto_download: bool | None = None) -> dict[str, Any]:
    return await sync_service.sync_once(auto_download=auto_download)


@app.get("/api/favorites")
def favorites() -> list[dict[str, Any]]:
    with db.connect(config.db_path) as conn:
        return db.list_favorites(conn)


@app.get("/api/videos")
def videos(
    favorite_id: int | None = None,
    q: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[dict[str, Any]]:
    with db.connect(config.db_path) as conn:
        rows = db.list_videos(conn, favorite_id=favorite_id, query=q, limit=limit, offset=offset)
    return [_with_media_urls(row) for row in rows]


@app.get("/api/videos/{bvid}")
def video_detail(bvid: str) -> dict[str, Any]:
    with db.connect(config.db_path) as conn:
        row = db.get_video(conn, bvid)
    if row is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return _with_media_urls(row)


@app.post("/api/videos/{bvid}/download")
def download_video(bvid: str) -> dict[str, Any]:
    with db.connect(config.db_path) as conn:
        row = db.get_video(conn, bvid)
        if row is None:
            raise HTTPException(status_code=404, detail="Video not found")
        try:
            path = downloader.download_video(row["bvid"], row["title"])
            db.update_download_result(conn, bvid, "done", str(path), None)
            conn.commit()
            return {"status": "done", "path": str(path)}
        except Exception as exc:
            db.update_download_result(conn, bvid, "failed", None, str(exc))
            conn.commit()
            raise HTTPException(status_code=500, detail=str(exc)) from exc


def _with_media_urls(row: dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    cover_path = item.get("cover_path")
    local_video_path = item.get("local_video_path")
    item["cover_src"] = _local_media_url(cover_path) or item.get("cover_url")
    item["video_src"] = _local_media_url(local_video_path)
    return item


def _local_media_url(path_value: str | None) -> str | None:
    if not path_value:
        return None
    path = Path(path_value)
    try:
        relative = path.relative_to(config.storage.data_dir)
    except ValueError:
        return None
    return "/media/" + relative.as_posix()
