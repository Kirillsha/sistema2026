from __future__ import annotations

from typing import Any

from maxapi import F, Router
from maxapi.filters.command import Command, CommandStart
from maxapi.types import BotStarted, MessageCallback, MessageCreated

from app.config import now_iso
from app.db import Database
from app.family import FamilyScenario, parse_family_id
from app.keyboards import menu_keyboard
from app.sessions import ScenarioManager
from app.survey import SurveyScenario
from app.texts import (
    CHOOSE_BRANCH_TEXT,
    FAMILY_INVALID_TEXT,
    START_TEXT,
    STALE_BUTTON_TEXT,
    UNKNOWN_MESSAGE_TEXT,
    family_prompt_text,
    family_success_text,
)


class BotHandlers:
    """Команды и кнопки главного меню (вне активного сценария)."""

    def __init__(
        self,
        manager: ScenarioManager,
        db: Database,
        config: dict[str, Any],
        survey: SurveyScenario,
        family: FamilyScenario,
    ):
        self.manager = manager
        self.db = db
        self.config = config
        self.survey = survey
        self.family = family
        self.router = Router()

        @self.router.bot_started()
        async def on_bot_started(event: BotStarted):
            await self._send_start(event)

        @self.router.message_created(CommandStart())
        async def on_start(event: MessageCreated):
            await self._send_start(event)

        @self.router.message_created(Command("family"))
        async def on_family(event: MessageCreated, args: list[str]):
            await self._on_family_command(event, args)

        @self.router.message_created(Command("cancel"))
        async def on_cancel(event: MessageCreated):
            await self.manager.clear(event.from_user.user_id)
            await event.message.answer(
                text="Действие отменено. Отправьте /start, чтобы начать заново."
            )

        @self.router.message_callback(F.callback.payload == "menu:adult")
        async def on_menu_adult(event: MessageCallback):
            await self.survey.start_branch(event, "adult")

        @self.router.message_callback(F.callback.payload == "menu:child")
        async def on_menu_child(event: MessageCallback):
            await self.survey.start_branch(event, "child")

        @self.router.message_callback(F.callback.payload == "menu:home")
        async def on_menu_home(event: MessageCallback):
            await self.manager.clear(event.from_user.user_id)
            await event.message.edit(
                text=CHOOSE_BRANCH_TEXT,
                attachments=[menu_keyboard()],
            )

        @self.router.message_callback()
        async def on_stale_callback(event: MessageCallback):
            try:
                await event.answer(notification=STALE_BUTTON_TEXT)
            except Exception:
                pass

        @self.router.message_created()
        async def on_unknown_message(event: MessageCreated):
            await event.message.answer(text=UNKNOWN_MESSAGE_TEXT)

    async def _send_start(self, event: MessageCreated | BotStarted) -> None:
        if isinstance(event, MessageCreated):
            user_id = event.from_user.user_id
            target = event.message
        else:
            user_id = event.user.user_id
            target = None

        await self.manager.clear(user_id)
        self.db.ensure_user(user_id, now_iso())
        if target is not None:
            await target.answer(text=START_TEXT, attachments=[menu_keyboard()])
        else:
            await event.bot.send_message(
                user_id=user_id,
                text=START_TEXT,
                attachments=[menu_keyboard()],
            )

    async def _on_family_command(self, event: MessageCreated, args: list[str]) -> None:
        user_id = event.from_user.user_id
        self.db.ensure_user(user_id, now_iso())

        if not args:
            await self.manager.start(
                user_id,
                "family",
                "waiting_id",
            )
            await event.message.answer(
                text=family_prompt_text(self.db.get_family_id(user_id))
            )
            return

        if len(args) != 1:
            await event.message.answer(text=FAMILY_INVALID_TEXT)
            return

        family_id = parse_family_id(args[0])
        if family_id is None:
            await event.message.answer(text=FAMILY_INVALID_TEXT)
            return

        self.family.save_family_id(user_id, family_id)
        await self.manager.clear(user_id)
        await event.message.answer(text=family_success_text(family_id))
