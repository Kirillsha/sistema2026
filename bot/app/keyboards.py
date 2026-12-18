from __future__ import annotations

from typing import Any, Iterable, Sequence

from maxapi.types import CallbackButton
from maxapi.utils.inline_keyboard import InlineKeyboardBuilder


ButtonRow = Sequence[tuple[str, str]]


def build_keyboard(rows: Iterable[ButtonRow]) -> Any:
    builder = InlineKeyboardBuilder()
    for row in rows:
        buttons = [CallbackButton(text=label, payload=payload) for label, payload in row]
        if buttons:
            builder.row(*buttons)
    return builder.as_markup()


def menu_keyboard() -> Any:
    return build_keyboard(
        [
            [("👤 Взрослый", "menu:adult"), ("🧒 Ребёнок", "menu:child")],
        ]
    )


def repeat_keyboard() -> Any:
    return build_keyboard([[("Оценить повторно", "menu:home")]])
