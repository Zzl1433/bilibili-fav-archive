from __future__ import annotations

import asyncio
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from .sync_service import SyncService


class SyncScheduler:
    def __init__(self, service: SyncService, interval_minutes: int) -> None:
        self.service = service
        self.interval_minutes = interval_minutes
        self.scheduler = AsyncIOScheduler(timezone="UTC")
        self.last_result: dict[str, Any] | None = None
        self.last_error: str | None = None
        self.running = False

    def start(self) -> None:
        if self.running:
            return
        self.scheduler.add_job(
            self.run_once,
            "interval",
            minutes=self.interval_minutes,
            id="sync-favorites",
            replace_existing=True,
            max_instances=1,
        )
        self.scheduler.start()
        self.running = True

    def shutdown(self) -> None:
        if self.running:
            self.scheduler.shutdown(wait=False)
            self.running = False

    async def run_once(self) -> dict[str, Any]:
        try:
            self.last_result = await self.service.sync_once()
            self.last_error = None
            return self.last_result
        except Exception as exc:
            self.last_error = str(exc)
            raise

    def trigger_background(self) -> None:
        asyncio.create_task(self.run_once())

    def status(self) -> dict[str, Any]:
        jobs = self.scheduler.get_jobs() if self.running else []
        return {
            "running": self.running,
            "interval_minutes": self.interval_minutes,
            "next_run": jobs[0].next_run_time.isoformat() if jobs and jobs[0].next_run_time else None,
            "last_result": self.last_result,
            "last_error": self.last_error,
        }
