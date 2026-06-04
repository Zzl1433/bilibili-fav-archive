from __future__ import annotations

from typing import Any

import httpx


API_BASE = "https://api.bilibili.com"


class BilibiliClientError(RuntimeError):
    pass


class BilibiliClient:
    def __init__(self, cookie: str, timeout: float = 20.0) -> None:
        self.cookie = cookie.strip()
        self.headers = {
            "User-Agent": "Mozilla/5.0 BiliFavArchive/1.0",
            "Referer": "https://www.bilibili.com/",
        }
        if self.cookie:
            self.headers["Cookie"] = self.cookie
        self.timeout = timeout

    async def list_favorites(self, user_id: str) -> list[dict[str, Any]]:
        data = await self._get_json(
            "/x/v3/fav/folder/created/list-all",
            {"up_mid": user_id},
        )
        items = data.get("list") or []
        return [self._normalize_favorite(item) for item in items]

    async def list_favorite_medias(
        self,
        favorite_id: int,
        page_size: int = 20,
    ) -> list[dict[str, Any]]:
        page = 1
        all_items: list[dict[str, Any]] = []
        while True:
            data = await self._get_json(
                "/x/v3/fav/resource/list",
                {
                    "media_id": favorite_id,
                    "pn": page,
                    "ps": page_size,
                    "keyword": "",
                    "order": "mtime",
                    "type": 0,
                    "tid": 0,
                    "platform": "web",
                },
            )
            medias = data.get("medias") or []
            all_items.extend(medias)
            info = data.get("info") or {}
            total = int(info.get("media_count") or len(all_items))
            if not medias or len(all_items) >= total:
                break
            page += 1
        return all_items

    async def download_cover(self, url: str, target_path) -> bool:
        if not url:
            return False
        async with httpx.AsyncClient(headers=self.headers, timeout=self.timeout, follow_redirects=True) as client:
            response = await client.get(url)
            response.raise_for_status()
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(response.content)
        return True

    async def _get_json(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(headers=self.headers, timeout=self.timeout) as client:
            response = await client.get(f"{API_BASE}{path}", params=params)
            response.raise_for_status()
            payload = response.json()
        code = payload.get("code")
        if code != 0:
            message = payload.get("message") or payload.get("msg") or "unknown Bilibili API error"
            raise BilibiliClientError(f"Bilibili API returned {code}: {message}")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise BilibiliClientError("Bilibili API response did not contain an object data field")
        return data

    def _normalize_favorite(self, item: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": int(item.get("id") or item.get("media_id")),
            "title": item.get("title") or item.get("name") or "未命名收藏夹",
            "media_count": int(item.get("media_count") or 0),
            "created_at": item.get("ctime"),
            "updated_at": item.get("mtime"),
        }
