from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path) -> None:
    with connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS favorites (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                media_count INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER,
                updated_at INTEGER,
                synced_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS videos (
                bvid TEXT PRIMARY KEY,
                aid INTEGER,
                title TEXT NOT NULL,
                intro TEXT,
                cover_url TEXT,
                cover_path TEXT,
                owner_name TEXT,
                owner_mid INTEGER,
                duration INTEGER,
                pubtime INTEGER,
                fav_time INTEGER,
                favorite_id INTEGER,
                favorite_title TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                local_video_path TEXT,
                download_status TEXT NOT NULL DEFAULT 'pending',
                download_error TEXT,
                raw_json_path TEXT,
                synced_at TEXT NOT NULL,
                FOREIGN KEY (favorite_id) REFERENCES favorites(id) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_videos_favorite_id ON videos(favorite_id);
            CREATE INDEX IF NOT EXISTS idx_videos_synced_at ON videos(synced_at);
            """
        )


def upsert_favorite(conn: sqlite3.Connection, favorite: dict[str, Any], synced_at: str) -> None:
    conn.execute(
        """
        INSERT INTO favorites (id, title, media_count, created_at, updated_at, synced_at)
        VALUES (:id, :title, :media_count, :created_at, :updated_at, :synced_at)
        ON CONFLICT(id) DO UPDATE SET
            title = excluded.title,
            media_count = excluded.media_count,
            created_at = excluded.created_at,
            updated_at = excluded.updated_at,
            synced_at = excluded.synced_at
        """,
        {
            "id": favorite["id"],
            "title": favorite["title"],
            "media_count": favorite.get("media_count", 0),
            "created_at": favorite.get("created_at"),
            "updated_at": favorite.get("updated_at"),
            "synced_at": synced_at,
        },
    )


def upsert_video(conn: sqlite3.Connection, video: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO videos (
            bvid, aid, title, intro, cover_url, cover_path, owner_name, owner_mid,
            duration, pubtime, fav_time, favorite_id, favorite_title, status,
            local_video_path, download_status, download_error, raw_json_path, synced_at
        ) VALUES (
            :bvid, :aid, :title, :intro, :cover_url, :cover_path, :owner_name, :owner_mid,
            :duration, :pubtime, :fav_time, :favorite_id, :favorite_title, :status,
            :local_video_path, :download_status, :download_error, :raw_json_path, :synced_at
        )
        ON CONFLICT(bvid) DO UPDATE SET
            aid = excluded.aid,
            title = excluded.title,
            intro = excluded.intro,
            cover_url = excluded.cover_url,
            cover_path = COALESCE(excluded.cover_path, videos.cover_path),
            owner_name = excluded.owner_name,
            owner_mid = excluded.owner_mid,
            duration = excluded.duration,
            pubtime = excluded.pubtime,
            fav_time = excluded.fav_time,
            favorite_id = excluded.favorite_id,
            favorite_title = excluded.favorite_title,
            status = excluded.status,
            local_video_path = COALESCE(excluded.local_video_path, videos.local_video_path),
            download_status = CASE
                WHEN videos.download_status = 'done' THEN videos.download_status
                ELSE excluded.download_status
            END,
            download_error = excluded.download_error,
            raw_json_path = excluded.raw_json_path,
            synced_at = excluded.synced_at
        """,
        video,
    )


def mark_missing_videos(conn: sqlite3.Connection, favorite_id: int, seen_bvids: set[str], synced_at: str) -> int:
    rows = conn.execute(
        "SELECT bvid FROM videos WHERE favorite_id = ? AND status = 'active'",
        (favorite_id,),
    ).fetchall()
    missing = [row["bvid"] for row in rows if row["bvid"] not in seen_bvids]
    if not missing:
        return 0
    conn.executemany(
        "UPDATE videos SET status = 'removed_from_favorite', synced_at = ? WHERE bvid = ?",
        [(synced_at, bvid) for bvid in missing],
    )
    return len(missing)


def list_favorites(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT f.*, COUNT(v.bvid) AS saved_count
        FROM favorites f
        LEFT JOIN videos v ON v.favorite_id = f.id
        GROUP BY f.id
        ORDER BY f.updated_at DESC, f.id DESC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def list_videos(
    conn: sqlite3.Connection,
    favorite_id: int | None = None,
    query: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if favorite_id is not None:
        clauses.append("favorite_id = ?")
        params.append(favorite_id)
    if query:
        clauses.append("(title LIKE ? OR owner_name LIKE ? OR intro LIKE ?)")
        like = f"%{query}%"
        params.extend([like, like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT * FROM videos
        {where}
        ORDER BY fav_time DESC, synced_at DESC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()
    return [dict(row) for row in rows]


def get_video(conn: sqlite3.Connection, bvid: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM videos WHERE bvid = ?", (bvid,)).fetchone()
    return dict(row) if row else None


def update_download_result(
    conn: sqlite3.Connection,
    bvid: str,
    status: str,
    local_video_path: str | None = None,
    error: str | None = None,
) -> None:
    conn.execute(
        """
        UPDATE videos
        SET download_status = ?, local_video_path = COALESCE(?, local_video_path), download_error = ?
        WHERE bvid = ?
        """,
        (status, local_video_path, error, bvid),
    )
