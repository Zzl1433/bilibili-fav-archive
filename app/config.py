from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = BASE_DIR / "config.yaml"
EXAMPLE_CONFIG_PATH = BASE_DIR / "config.example.yaml"


@dataclass(frozen=True)
class BilibiliConfig:
    cookie: str
    user_id: str


@dataclass(frozen=True)
class SyncConfig:
    interval_minutes: int = 5
    auto_download: bool = False
    page_size: int = 20


@dataclass(frozen=True)
class StorageConfig:
    data_dir: Path


@dataclass(frozen=True)
class DownloadConfig:
    quality: str = "bestvideo+bestaudio/best"


@dataclass(frozen=True)
class AppConfig:
    bilibili: BilibiliConfig
    sync: SyncConfig
    storage: StorageConfig
    download: DownloadConfig

    @property
    def db_path(self) -> Path:
        return self.storage.data_dir / "archive.db"

    @property
    def covers_dir(self) -> Path:
        return self.storage.data_dir / "covers"

    @property
    def videos_dir(self) -> Path:
        return self.storage.data_dir / "videos"

    @property
    def metadata_dir(self) -> Path:
        return self.storage.data_dir / "metadata"


def load_config(path: Path | None = None) -> AppConfig:
    config_path = path or DEFAULT_CONFIG_PATH
    if not config_path.exists():
        config_path = EXAMPLE_CONFIG_PATH

    raw = _read_yaml(config_path)
    storage_raw = raw.get("storage", {})
    data_dir = Path(storage_raw.get("data_dir", "./data"))
    if not data_dir.is_absolute():
        data_dir = BASE_DIR / data_dir

    bili_raw = raw.get("bilibili", {})
    sync_raw = raw.get("sync", {})
    download_raw = raw.get("download", {})

    return AppConfig(
        bilibili=BilibiliConfig(
            cookie=str(bili_raw.get("cookie", "")),
            user_id=str(bili_raw.get("user_id", "")),
        ),
        sync=SyncConfig(
            interval_minutes=int(sync_raw.get("interval_minutes", 5)),
            auto_download=bool(sync_raw.get("auto_download", False)),
            page_size=int(sync_raw.get("page_size", 20)),
        ),
        storage=StorageConfig(data_dir=data_dir),
        download=DownloadConfig(quality=str(download_raw.get("quality", "bestvideo+bestaudio/best"))),
    )


def ensure_data_dirs(config: AppConfig) -> None:
    config.storage.data_dir.mkdir(parents=True, exist_ok=True)
    config.covers_dir.mkdir(parents=True, exist_ok=True)
    config.videos_dir.mkdir(parents=True, exist_ok=True)
    config.metadata_dir.mkdir(parents=True, exist_ok=True)


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Config file must contain a YAML object: {path}")
    return data
