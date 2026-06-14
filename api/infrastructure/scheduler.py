import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from infrastructure.config import get_settings

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None


def start(job) -> None:
    global _scheduler
    if _scheduler is not None:
        return
    settings = get_settings()

    async def scheduled_run():
        logger.info("scheduler: firing track_all (every %dh)", settings.track_interval_hours)
        await job()

    _scheduler = AsyncIOScheduler(timezone="UTC")
    _scheduler.add_job(
        scheduled_run, "interval", hours=settings.track_interval_hours, id="track_all", replace_existing=True
    )
    _scheduler.start()
    logger.info("scheduler: started, track_all registered every %dh", settings.track_interval_hours)


def shutdown() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
