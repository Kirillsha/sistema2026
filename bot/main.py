from __future__ import annotations

import asyncio
import logging

import redis.asyncio as aioredis
from maxapi import Bot, Dispatcher
from maxapi.enums import TextFormat

from app.config import RuntimeSettings, load_runtime_settings
from app.db import Database
from app.family import FamilyScenario
from app.handlers import BotHandlers
from app.sessions import (
    ErrorMiddleware,
    ScenarioManager,
    ScenarioMiddleware,
    SessionStore,
)
from app.survey import SurveyScenario

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s() | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    root.handlers.clear()
    root.addHandler(handler)
    logging.getLogger("httpx").setLevel(logging.WARNING)


def build_application(settings: RuntimeSettings, redis_client):
    """Собирает БД, сценарии, обработчики, бота и диспетчер."""
    db = Database(settings.db_path)
    db.initialize_schema()

    bot_config = settings.config["bot"]
    store = SessionStore(
        redis_client=redis_client,
        ttl_seconds=int(bot_config.get("session_ttl_seconds", 1800)),
        key_prefix=str(bot_config.get("redis_key_prefix", "sistema:feedback")),
    )
    manager = ScenarioManager(store)
    survey = SurveyScenario(manager, db, settings.config)
    family = FamilyScenario(db, settings.config)
    manager.include(survey.router, family.router)

    handlers = BotHandlers(
        manager=manager,
        db=db,
        config=settings.config,
        survey=survey,
        family=family,
    )

    bot = Bot(token=settings.bot_token, format=TextFormat.HTML)
    dispatcher = Dispatcher()
    dispatcher.include_routers(handlers.router)
    dispatcher.register_outer_middleware(ErrorMiddleware())
    dispatcher.register_outer_middleware(ScenarioMiddleware(store, manager))
    return bot, dispatcher, db


async def main() -> None:
    settings = load_runtime_settings()
    redis_client = aioredis.from_url(
        settings.redis_url,
        decode_responses=True,
        protocol=2,
    )
    try:
        await redis_client.ping()
    except Exception:
        logger.exception(
            "Не удалось подключиться к Redis. Проверьте, что сервер запущен "
            "и REDIS_URL в bot/.env корректен."
        )
        await redis_client.aclose()
        raise

    bot, dispatcher, db = build_application(settings, redis_client)
    logger.info("SQLite: %s", db.path)
    logger.info("Бот запускается (long polling)...")
    try:
        await dispatcher.start_polling(bot)
    finally:
        try:
            await bot.session.close()
        finally:
            await redis_client.aclose()
        logger.info("Бот остановлен")


if __name__ == "__main__":
    setup_logging()
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
