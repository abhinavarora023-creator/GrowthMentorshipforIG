from __future__ import annotations

import logging
import signal
import time
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from agent_1 import D2CNewsIntelligenceAgent
from agent_2 import GrowthContentStrategyAgent
from config import settings
from utils import IST


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)
logger = logging.getLogger("d2c_growth_engine")


def daily_pipeline() -> None:
    started_at = datetime.now(tz=IST)
    logger.info("Daily D2C Growth Intelligence pipeline started at %s", started_at.isoformat())

    news_path = D2CNewsIntelligenceAgent().run(lookback_hours=24)
    logger.info("Agent 1 completed: %s", news_path)

    content_paths = GrowthContentStrategyAgent().run(news_path)
    logger.info("Agent 2 completed: %s", content_paths)

    logger.info("Daily pipeline finished successfully")


def _schedule_parts() -> tuple[int, int]:
    hour, minute = settings.schedule_time_ist.split(":", maxsplit=1)
    return int(hour), int(minute)


def main() -> None:
    hour, minute = _schedule_parts()
    scheduler = BackgroundScheduler(timezone=IST)
    scheduler.add_job(
        daily_pipeline,
        CronTrigger(hour=hour, minute=minute, timezone=IST),
        id="daily_d2c_growth_intelligence",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info("Scheduler started. Daily run time: %02d:%02d IST", hour, minute)

    stop = False

    def _handle_stop(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    while not stop:
        time.sleep(1)

    scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped")


if __name__ == "__main__":
    main()
