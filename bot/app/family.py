from __future__ import annotations

import logging
from typing import Any

from maxapi.types import MessageCallback, MessageCreated

from app.config import now_iso
from app.db import Database
from app.sessions import ScenarioRouter, Session
from app.texts import (
    FAMILY_INVALID_TEXT,
    REMINDER_TEXT,
    family_prompt_text,
    family_success_text,
)

logger = logging.getLogger(__name__)


def parse_family_id(value: str) -> int | None:
    """family_id — только цифры, положительное число до 18 знаков."""
    value = value.strip()
    if not value.isdigit() or len(value) > 18:
        return None
    number = int(value)
    return number if number > 0 else None


class FamilyScenario:
    def __init__(self, db: Database, config: dict[str, Any]):
        self.db = db
        self.config = config
        self.router = ScenarioRouter("family")
        self.router.step("waiting_id")(self._step_waiting_id)

    def save_family_id(self, user_id: int, family_id: int) -> None:
        self.db.set_family_id(user_id, family_id, now_iso())

    async def _step_waiting_id(
        self, event: MessageCreated | MessageCallback, session: Session
    ) -> None:
        if isinstance(event, MessageCallback):
            try:
                await event.answer(
                    notification="Отправьте family_id цифрами одним сообщением или /cancel."
                )
            except Exception:
                logger.exception("Не удалось ответить на callback в сценарии family")
            return

        family_id = parse_family_id(event.message.body.text or "")
        if family_id is None:
            await event.message.answer(text=FAMILY_INVALID_TEXT)
            return

        self.save_family_id(session.user_id, family_id)
        logger.info("Пользователь %s привязал family_id=%s", session.user_id, family_id)
        await session.clear()
        await event.message.answer(text=family_success_text(family_id))
