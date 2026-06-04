from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from .config import AppConfig


INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\r\n]+')


def safe_filename(value: str, max_length: int = 120) -> str:
    cleaned = INVALID_FILENAME_CHARS.sub("_", value).strip(" ._")
    return (cleaned or "untitled")[:max_length]


class DownloadService:
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def download_video(self, bvid: str, title: str) -> Path:
        target_dir = self.config.videos_dir / bvid
        target_dir.mkdir(parents=True, exist_ok=True)
        output_template = str(target_dir / f"{safe_filename(title)}.%(ext)s")
        url = f"https://www.bilibili.com/video/{bvid}"
        command = [
            sys.executable,
            "-m",
            "yt_dlp",
            "--no-progress",
            "-f",
            self.config.download.quality,
            "-o",
            output_template,
        ]
        cookie = self.config.bilibili.cookie.strip()
        if cookie:
            command.extend(["--add-header", f"Cookie: {cookie}"])
        command.append(url)

        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode != 0:
            error = (result.stderr or result.stdout or "yt-dlp failed").strip()
            raise RuntimeError(error)

        candidates = sorted(target_dir.glob(f"{safe_filename(title)}.*"), key=lambda p: p.stat().st_mtime, reverse=True)
        if candidates:
            return candidates[0]
        raise RuntimeError("yt-dlp finished but no output file was found")
