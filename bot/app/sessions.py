from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from maxapi.enums import ChatType
from maxapi.filters.middleware import BaseMiddleware
from maxapi.types import MessageCallback, MessageCreated

logger = logging.getLogger(__name__)

COMMAND_RE = re.compile(r"^(?:@\w+\s+)?/\w+")
CANCEL_TEXT = "Действие отменено. Чтобы начать снова, отправьте /start."


class SessionStore:
    """Хранит состояние сценария в Redis с TTL."""

    def __init__(self, redis_client: Any, ttl_seconds: int, key_prefix: str):
        self.redis = redis_client
        self.ttl_seconds = ttl_seconds
        self.key_prefix = key_prefix

    def _key(self, user_id: int) -> str:
        return f"{self.key_prefix}:state:{user_id}"

    async def ping(self) -> bool:
        return bool(await self.redis.ping())

    async def get(self, user_id: int) -> dict[str, Any] | None:
        raw = await self.redis.get(self._key(user_id))
        if raw is None:
            return None
        try:
            state = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            await self.delete(user_id)
            return None
        if not isinstance(state, dict) or "script" not in state or "step" not in state:
            await self.delete(user_id)
            return None
        return state

    async def save(self, user_id: int, state: dict[str, Any]) -> None:
        await self.redis.set(
            self._key(user_id),
            json.dumps(state, ensure_ascii=False),
            ex=self.ttl_seconds,
        )

    async def delete(self, user_id: int) -> None:
        await self.redis.delete(self._key(user_id))


@dataclass
class Session:
    user_id: int
    script: str
    step: str
    data: dict[str, Any]
    store: SessionStore
    cleared: bool = field(default=False, init=False)

    def update(self, *, step: str | None = None, **values: Any) -> None:
        if step is not None:
            self.step = step
        self.data.update(values)

    def to_state(self) -> dict[str, Any]:
        return {"script": self.script, "step": self.step, "data": self.data}

    async def clear(self) -> None:
        await self.store.delete(self.user_id)
        self.cleared = True


class ScenarioRouter:
    """Набор шагов одного сценария, по аналогии с CRouter из примера."""

    def __init__(self, script: str):
        self.script = script
        self.steps: dict[str, Callable[[Any, Session], Awaitable[None]]] = {}

    def step(self, name: str):
        def decorator(func: Callable[[Any, Session], Awaitable[None]]):
            self.steps[name] = func
            return func

        return decorator


class ScenarioManager:
    def __init__(self, store: SessionStore):
        self.store = store
        self.scenarios: dict[str, dict[str, Callable[[Any, Session], Awaitable[None]]]] = {}

    def include(self, *routers: ScenarioRouter) -> None:
        for router in routers:
            self.scenarios[router.script] = router.steps

    async def start(
        self,
        user_id: int,
        script: str,
        step: str,
        **data: Any,
    ) -> Session:
        session = Session(
            user_id=user_id,
            script=script,
            step=step,
            data=dict(data),
            store=self.store,
        )
        await self.store.save(user_id, session.to_state())
        return session

    async def clear(self, user_id: int) -> None:
        await self.store.delete(user_id)

    async def handle(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        if isinstance(event, MessageCallback) and event.callback.payload == "s:cancel":
            await session.clear()
            if event.message is not None:
                await event.message.edit(text=CANCEL_TEXT, attachments=[])
            return

        handler = self.scenarios.get(session.script, {}).get(session.step)
        if handler is None:
            logger.warning(
                "Нет обработчика для сценария %s, шага %s",
                session.script,
                session.step,
            )
            await session.clear()
            await _notify_session_lost(event)
            return

        await handler(event, session)
        if not session.cleared:
            await self.store.save(session.user_id, session.to_state())


async def _notify_session_lost(event: MessageCreated | MessageCallback) -> None:
    text = "Сессия устарела. Отправьте /start, чтобы начать заново."
    if isinstance(event, MessageCallback):
        try:
            await event.answer(notification=text)
        except Exception:
            logger.exception("Не удалось ответить на устаревший callback")
    elif isinstance(event, MessageCreated):
        await event.message.answer(text=text)


def _is_command_message(event: MessageCreated | MessageCallback) -> bool:
    if not isinstance(event, MessageCreated):
        return False
    text = (event.message.body.text or "").strip()
    return bool(COMMAND_RE.match(text))


def _is_dialog(event: Any) -> bool:
    chat = getattr(event, "chat", None)
    return chat is None or getattr(chat, "type", None) == ChatType.DIALOG


class ScenarioMiddleware(BaseMiddleware):
    """Если у пользователя есть активный сценарий — событие идёт в него.

    Команды (/start, /family, /cancel) всегда пропускаются в обычные
    обработчики, чтобы команда могла прервать текущий сценарий.
    """

    def __init__(self, store: SessionStore, manager: ScenarioManager):
        self.store = store
        self.manager = manager

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, (MessageCreated, MessageCallback)):
            return await handler(event, data)
        if not _is_dialog(event):
            return await handler(event, data)
        if _is_command_message(event):
            return await handler(event, data)

        state = await self.store.get(event.from_user.user_id)
        if state is None:
            return await handler(event, data)

        session = Session(
            user_id=event.from_user.user_id,
            script=state["script"],
            step=state["step"],
            data=dict(state.get("data") or {}),
            store=self.store,
        )
        await self.manager.handle(event, session)
        return None


class ErrorMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except Exception:
            logger.exception("Необработанная ошибка при обработке события")
            text = "Что-то пошло не так. Попробуйте ещё раз или отправьте /start."
            try:
                if isinstance(event, MessageCreated):
                    await event.message.answer(text=text)
                elif isinstance(event, MessageCallback):
                    await event.answer(notification=text)
            except Exception:
                logger.exception("Не удалось сообщить пользователю об ошибке")
            return None
