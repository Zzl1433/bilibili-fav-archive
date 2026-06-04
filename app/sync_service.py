from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import db
from .bilibili_client import BilibiliClient
from .config import AppConfig
from .download_service import DownloadService, safe_filename


class SyncService:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.client = BilibiliClient(config.bilibili.cookie)
        self.downloader = DownloadService(config)

    async def sync_once(self, auto_download: bool | None = None) -> dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()
        should_download = self.config.sync.auto_download if auto_download is None else auto_download
        favorites = await self.client.list_favorites(self.config.bilibili.user_id)
        result = {"favorites": len(favorites), "videos": 0, "removed": 0, "downloaded": 0, "errors": []}

        with db.connect(self.config.db_path) as conn:
            for favorite in favorites:
                db.upsert_favorite(conn, favorite, started_at)
                medias = await self.client.list_favorite_medias(favorite["id"], self.config.sync.page_size)
                seen_bvids: set[str] = set()
                for media in medias:
                    video = await self._build_video_record(media, favorite, started_at)
                    if not video.get("bvid"):
                        continue
                    seen_bvids.add(video["bvid"])
                    db.upsert_video(conn, video)
                    result["videos"] += 1
                    if should_download and video["status"] == "active":
                        try:
                            path = self.downloader.download_video(video["bvid"], video["title"])
                            db.update_download_result(conn, video["bvid"], "done", str(path), None)
                            result["downloaded"] += 1
                        except Exception as exc:
                            db.update_download_result(conn, video["bvid"], "failed", None, str(exc))
                            result["errors"].append({"bvid": video["bvid"], "error": str(exc)})
                result["removed"] += db.mark_missing_videos(conn, favorite["id"], seen_bvids, started_at)
        return result

    async def _build_video_record(
        self,
        media: dict[str, Any],
        favorite: dict[str, Any],
        synced_at: str,
    ) -> dict[str, Any]:
        bvid = str(media.get("bvid") or "")
        title = str(media.get("title") or "未命名视频")
        cover_url = str(media.get("cover") or "")
        owner = media.get("upper") or {}
        status = "active" if int(media.get("attr") or 0) == 0 else "unavailable"
        raw_path = self._write_metadata(bvid, media) if bvid else None
        cover_path = await self._save_cover(bvid, cover_url) if bvid and cover_url else None

        return {
            "bvid": bvid,
            "aid": media.get("id") or media.get("aid"),
            "title": title,
            "intro": media.get("intro") or media.get("desc"),
            "cover_url": cover_url,
            "cover_path": str(cover_path) if cover_path else None,
            "owner_name": owner.get("name"),
            "owner_mid": owner.get("mid"),
            "duration": media.get("duration"),
            "pubtime": media.get("pubtime") or media.get("ctime"),
            "fav_time": media.get("fav_time") or media.get("mtime"),
            "favorite_id": favorite["id"],
            "favorite_title": favorite["title"],
            "status": status,
            "local_video_path": None,
            "download_status": "pending",
            "download_error": None,
            "raw_json_path": str(raw_path) if raw_path else None,
            "synced_at": synced_at,
        }

    def _write_metadata(self, bvid: str, media: dict[str, Any]) -> Path:
        path = self.config.metadata_dir / f"{safe_filename(bvid)}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(media, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    async def _save_cover(self, bvid: str, cover_url: str) -> Path | None:
        suffix = ".jpg"
        if ".png" in cover_url.lower():
            suffix = ".png"
        path = self.config.covers_dir / f"{safe_filename(bvid)}{suffix}"
        if path.exists():
            return path
        try:
            await self.client.download_cover(cover_url, path)
            return path
        except Exception:
            return None
