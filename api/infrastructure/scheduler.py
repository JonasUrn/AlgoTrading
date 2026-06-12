from apscheduler.schedulers.asyncio import AsyncIOScheduler

from infrastructure.config import get_settings

_scheduler: AsyncIOScheduler | None = None


def start(job) -> None:
    global _scheduler
    if _scheduler is not None:
        return
    settings = get_settings()
    _scheduler = AsyncIOScheduler(timezone="UTC")
    _scheduler.add_job(job, "interval", hours=settings.track_interval_hours, id="track_all", replace_existing=True)
    _scheduler.start()


def shutdown() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
