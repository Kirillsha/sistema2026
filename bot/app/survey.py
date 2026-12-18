from __future__ import annotations

import logging
from typing import Any

from maxapi.types import MessageCallback, MessageCreated

from app.config import BOT_DIR, now_iso
from app.db import Database
from app.keyboards import build_keyboard, repeat_keyboard
from app.media import load_max_image
from app.sessions import ScenarioManager, ScenarioRouter, Session
from app.texts import (
    CHILD_GREETING_TEXT,
    REMINDER_TEXT,
    adult_success_text,
    child_emotion_text,
    child_reasons_text,
    child_success_text,
    comment_text,
    comment_too_long_text,
    consent_text,
    improve_text,
    likes_text,
    rating_text,
    touchpoint_text,
)

logger = logging.getLogger(__name__)

TOAST_CHOOSE_OPTION = "Пожалуйста, выберите вариант из сообщения."
TOAST_SELECT_TAG = "Сначала выберите хотя бы одну плашку."


def _chunks(items: list[tuple[str, str]], size: int = 2) -> list[list[tuple[str, str]]]:
    return [items[index : index + size] for index in range(0, len(items), size)]


class SurveyScenario:
    """Две ветки опроса в одном сценарии survey."""

    def __init__(self, manager: ScenarioManager, db: Database, config: dict[str, Any]):
        self.manager = manager
        self.db = db
        self.config = config
        image_path = BOT_DIR / config["bot"]["child_greeting_image"]
        self.child_greeting_media = load_max_image(image_path)
        self.router = ScenarioRouter("survey")
        self.router.step("consent")(self._step_consent)
        self.router.step("touchpoint")(self._step_touchpoint)
        self.router.step("adult_rating")(self._step_adult_rating)
        self.router.step("adult_likes")(self._step_adult_likes)
        self.router.step("adult_improve")(self._step_adult_improve)
        self.router.step("adult_comment")(self._step_adult_comment)
        self.router.step("child_emotion")(self._step_child_emotion)
        self.router.step("child_reasons")(self._step_child_reasons)

    # ------------------------------------------------------------------
    # Запуск ветки из главного меню
    # ------------------------------------------------------------------
    async def start_branch(self, event: MessageCallback, branch: str) -> None:
        user_id = event.from_user.user_id
        timestamp = now_iso()
        self.db.ensure_user(user_id, timestamp)
        await self.manager.clear(user_id)

        if branch == "child" and not self.db.has_consent(user_id):
            await self.manager.start(user_id, "survey", "consent", branch="child")
            await event.message.edit(
                text=consent_text(self.config),
                attachments=[self._consent_keyboard()],
            )
            return

        await self.manager.start(user_id, "survey", "touchpoint", branch=branch)
        if branch == "child":
            await self._show_child_greeting_and_touchpoints(event)
            return
        await self._render_touchpoints(event, branch)

    async def _show_child_greeting_and_touchpoints(
        self, event: MessageCallback
    ) -> None:
        # Сначала превращаем текущее сообщение в приветствие Нэппи: так оно
        # останется выше следующего сообщения с выбором точки контакта.
        await event.message.edit(
            text=CHILD_GREETING_TEXT,
            attachments=[self.child_greeting_media],
        )
        await event.bot.send_message(
            user_id=event.from_user.user_id,
            text=touchpoint_text(self.config, "child"),
            attachments=[self._touchpoint_keyboard("child")],
        )

    def _consent_keyboard(self):
        return build_keyboard(
            [
                [("✅ Подтверждаю", "s:consent:yes")],
                [("Отмена", "s:cancel")],
            ]
        )

    def _touchpoint_keyboard(self, branch: str):
        branch_config = self.config["branches"][branch]
        items = [
            (self.config["touchpoints"][touchpoint], f"s:tp:{touchpoint}")
            for touchpoint in branch_config["touchpoints"]
        ]
        rows = _chunks(items)
        rows.append([("Отменить", "s:cancel")])
        return build_keyboard(rows)

    async def _render_touchpoints(
        self, event: MessageCallback | MessageCreated, branch: str
    ) -> None:
        await self._render(
            event,
            touchpoint_text(self.config, branch),
            self._touchpoint_keyboard(branch),
        )

    # ------------------------------------------------------------------
    # Общие вспомогательные методы
    # ------------------------------------------------------------------
    @staticmethod
    def _payload(event: MessageCallback) -> str:
        return event.callback.payload

    async def _expect_callback(self, event: MessageCreated | MessageCallback) -> str | None:
        if isinstance(event, MessageCallback):
            return self._payload(event)
        await event.message.answer(text=REMINDER_TEXT)
        return None

    async def _toast(self, event: MessageCallback, text: str) -> None:
        try:
            await event.answer(notification=text)
        except Exception:
            logger.exception("Не удалось показать всплывающее уведомление")

    async def _render(
        self,
        event: MessageCreated | MessageCallback,
        text: str,
        keyboard: Any,
    ) -> None:
        if isinstance(event, MessageCallback):
            await event.message.edit(text=text, attachments=[keyboard])
        else:
            await event.message.answer(text=text, attachments=[keyboard])

    def _tag_keyboard(
        self,
        tags: list[str],
        selected: list[str],
        *,
        done_payload: str,
    ):
        items = []
        for tag in tags:
            label = self.config["tags"][tag]
            if tag in selected:
                label = f"✅ {label}"
            items.append((label, f"s:tag:{tag}"))
        rows = _chunks(items)
        rows.append([("Готово", done_payload)])
        rows.append([("Отменить", "s:cancel")])
        return build_keyboard(rows)

    # ------------------------------------------------------------------
    # Согласие родителя
    # ------------------------------------------------------------------
    async def _step_consent(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        payload = await self._expect_callback(event)
        if payload is None:
            return
        if payload != "s:consent:yes":
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        self.db.grant_consent(
            session.user_id,
            self.config["consent"]["version"],
            now_iso(),
        )
        session.update(step="touchpoint")
        await self._show_child_greeting_and_touchpoints(event)

    # ------------------------------------------------------------------
    # Выбор точки контакта
    # ------------------------------------------------------------------
    async def _step_touchpoint(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        payload = await self._expect_callback(event)
        if payload is None:
            return
        if not payload.startswith("s:tp:"):
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        touchpoint = payload.split(":", 2)[2]
        branch = session.data["branch"]
        allowed = self.config["branches"][branch]["touchpoints"]
        if touchpoint not in allowed:
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        session.data["touchpoint"] = touchpoint
        if branch == "adult":
            session.update(step="adult_rating")
            await self._render_rating(event, touchpoint)
        else:
            session.update(step="child_emotion")
            await self._render_emotions(event, touchpoint)

    def _rating_keyboard(self):
        rating = self.config["branches"]["adult"]["rating"]
        items = [(item["label"], f"s:rate:{item['score']}") for item in rating]
        return build_keyboard(
            [
                items,
                [("Отменить", "s:cancel")],
            ]
        )

    async def _render_rating(self, event: MessageCreated | MessageCallback, touchpoint: str) -> None:
        await self._render(
            event,
            rating_text(self.config, touchpoint),
            self._rating_keyboard(),
        )

    def _emotions_keyboard(self):
        emotions = self.config["branches"]["child"]["emotions"]
        items = [(item["label"], f"s:emotion:{item['score']}") for item in emotions]
        return build_keyboard(
            [
                items,
                [("Отменить", "s:cancel")],
            ]
        )

    async def _render_emotions(self, event: MessageCreated | MessageCallback, touchpoint: str) -> None:
        await self._render(
            event,
            child_emotion_text(self.config, touchpoint),
            self._emotions_keyboard(),
        )

    # ------------------------------------------------------------------
    # Взрослая ветка
    # ------------------------------------------------------------------
    async def _step_adult_rating(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        payload = await self._expect_callback(event)
        if payload is None:
            return
        if not payload.startswith("s:rate:"):
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        try:
            score = int(payload.split(":", 2)[2])
        except ValueError:
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        allowed_scores = {
            int(item["score"]) for item in self.config["branches"]["adult"]["rating"]
        }
        if score not in allowed_scores:
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        session.update(
            step="adult_likes",
            emotion_score=score,
            positive_tags=[],
        )
        await self._render_likes(event, session)

    async def _render_likes(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        touchpoint = session.data["touchpoint"]
        selected = session.data.get("positive_tags", [])
        keyboard = self._tag_keyboard(
            self.config["branches"]["adult"]["like_tags"],
            selected,
            done_payload="s:tags:done",
        )
        await self._render(event, likes_text(self.config, touchpoint), keyboard)

    async def _step_adult_likes(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        payload = await self._expect_callback(event)
        if payload is None:
            return

        if payload == "s:tags:done":
            if not session.data.get("positive_tags"):
                await self._toast(event, TOAST_SELECT_TAG)
                return
            session.update(step="adult_improve", improve_tags=[])
            await self._render_improve(event, session)
            return

        if not payload.startswith("s:tag:"):
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        tag = payload.split(":", 2)[2]
        allowed = self.config["branches"]["adult"]["like_tags"]
        if tag not in allowed:
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        selected: list[str] = session.data.setdefault("positive_tags", [])
        if tag in selected:
            selected.remove(tag)
        else:
            selected.append(tag)
        await self._render_likes(event, session)

    async def _render_improve(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        touchpoint = session.data["touchpoint"]
        selected = session.data.get("improve_tags", [])
        keyboard = self._tag_keyboard(
            self.config["branches"]["adult"]["improve_tags"],
            selected,
            done_payload="s:tags:done",
        )
        await self._render(event, improve_text(self.config, touchpoint), keyboard)

    async def _step_adult_improve(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        payload = await self._expect_callback(event)
        if payload is None:
            return

        if payload == "s:tags:done":
            if not session.data.get("improve_tags"):
                await self._toast(event, TOAST_SELECT_TAG)
                return
            session.update(step="adult_comment")
            await self._render_comment(event, session)
            return

        if not payload.startswith("s:tag:"):
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        tag = payload.split(":", 2)[2]
        allowed = self.config["branches"]["adult"]["improve_tags"]
        if tag not in allowed:
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        selected: list[str] = session.data.setdefault("improve_tags", [])
        if tag in selected:
            selected.remove(tag)
        else:
            selected.append(tag)
        await self._render_improve(event, session)

    async def _render_comment(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        touchpoint = session.data["touchpoint"]
        keyboard = build_keyboard(
            [
                [("Пропустить", "s:comment:skip")],
                [("Отменить", "s:cancel")],
            ]
        )
        await self._render(event, comment_text(self.config, touchpoint), keyboard)

    async def _step_adult_comment(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        if isinstance(event, MessageCallback):
            payload = self._payload(event)
            if payload == "s:comment:skip":
                await self._finish_adult(event, session, "")
                return
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        max_length = int(self.config["branches"]["adult"]["comment_max_length"])
        text = (event.message.body.text or "").strip()
        if not text:
            await event.message.answer(
                text="Напишите комментарий текстом или нажмите «Пропустить»."
            )
            return
        if len(text) > max_length:
            await event.message.answer(text=comment_too_long_text(max_length))
            return
        await self._finish_adult(event, session, text)

    async def _finish_adult(
        self,
        event: MessageCreated | MessageCallback,
        session: Session,
        comment: str,
    ) -> None:
        touchpoint = session.data["touchpoint"]
        score = int(session.data["emotion_score"])
        positive_tags = list(session.data.get("positive_tags", []))
        improve_tags = list(session.data.get("improve_tags", []))
        reward = self.config["rewards"]["adult"]["id"]
        family_id = self.db.get_family_id(session.user_id)

        event_id = self.db.add_feedback(
            guest_id=session.user_id,
            family_id=family_id,
            author_type="adult",
            touchpoint=touchpoint,
            emotion_score=score,
            tags=positive_tags + improve_tags,
            text=comment,
            timestamp=now_iso(),
            consent_flag=False,
            reward=reward,
        )
        logger.info(
            "Сохранён взрослый отзыв id=%s, user_id=%s, touchpoint=%s",
            event_id,
            session.user_id,
            touchpoint,
        )

        await session.clear()
        await self._render(
            event,
            adult_success_text(self.config, touchpoint, score),
            repeat_keyboard(),
        )

    # ------------------------------------------------------------------
    # Детская ветка
    # ------------------------------------------------------------------
    async def _step_child_emotion(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        payload = await self._expect_callback(event)
        if payload is None:
            return
        if not payload.startswith("s:emotion:"):
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        try:
            score = int(payload.split(":", 2)[2])
        except ValueError:
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        allowed_scores = {
            int(item["score"]) for item in self.config["branches"]["child"]["emotions"]
        }
        if score not in allowed_scores:
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        session.update(
            step="child_reasons",
            emotion_score=score,
            reasons=[],
        )
        await self._render_reasons(event, session)

    def _reasons_keyboard(self, score: int, selected: list[str]):
        allowed = self.config["branches"]["child"]["reasons"][str(score)]
        return self._tag_keyboard(allowed, selected, done_payload="s:tags:done")

    async def _render_reasons(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        touchpoint = session.data["touchpoint"]
        score = int(session.data["emotion_score"])
        selected = session.data.get("reasons", [])
        await self._render(
            event,
            child_reasons_text(self.config, touchpoint),
            self._reasons_keyboard(score, selected),
        )

    async def _step_child_reasons(self, event: MessageCreated | MessageCallback, session: Session) -> None:
        payload = await self._expect_callback(event)
        if payload is None:
            return

        if payload == "s:tags:done":
            if not session.data.get("reasons"):
                await self._toast(event, TOAST_SELECT_TAG)
                return
            await self._finish_child(event, session)
            return

        if not payload.startswith("s:tag:"):
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        tag = payload.split(":", 2)[2]
        score = int(session.data["emotion_score"])
        allowed = self.config["branches"]["child"]["reasons"][str(score)]
        if tag not in allowed:
            await self._toast(event, TOAST_CHOOSE_OPTION)
            return

        selected: list[str] = session.data.setdefault("reasons", [])
        if tag in selected:
            selected.remove(tag)
        else:
            selected.append(tag)
        await self._render_reasons(event, session)

    async def _finish_child(
        self, event: MessageCreated | MessageCallback, session: Session
    ) -> None:
        if not self.db.has_consent(session.user_id):
            session.update(step="consent", branch="child")
            await self._render(
                event,
                consent_text(self.config),
                self._consent_keyboard(),
            )
            return

        touchpoint = session.data["touchpoint"]
        score = int(session.data["emotion_score"])
        reasons = list(session.data.get("reasons", []))
        reward = self.config["rewards"]["child"]["id"]
        family_id = self.db.get_family_id(session.user_id)

        event_id = self.db.add_feedback(
            guest_id=session.user_id,
            family_id=family_id,
            author_type="child",
            touchpoint=touchpoint,
            emotion_score=score,
            tags=reasons,
            text="",
            timestamp=now_iso(),
            consent_flag=True,
            reward=reward,
        )
        sticker_count = self.db.count_child_feedback(session.user_id)
        logger.info(
            "Сохранён детский отзыв id=%s, user_id=%s, touchpoint=%s",
            event_id,
            session.user_id,
            touchpoint,
        )

        await session.clear()
        await self._render(
            event,
            child_success_text(self.config, touchpoint, score, sticker_count),
            repeat_keyboard(),
        )
