from __future__ import annotations

from typing import Any

START_TEXT = (
    "👋 <b>Здравствуйте!</b>\n\n"
    "Я — бот «Эмоциональный контур гостя» отелей Cosmos. "
    "Помогите отелю узнать, что радует вас и ваших детей: "
    "оставьте короткий отзыв о впечатлении, которое только что пережили.\n\n"
    "Выберите, кто хочет оставить отзыв. Для детской ветки потребуется "
    "подтверждение родителя.\n\n"
    "<b>Команды</b>\n"
    "/family — привязать family_id вручную. Например: <code>/family 101</code>\n"
    "/cancel — отменить текущий опрос\n"
    "/start — открыть это меню\n\n"
    "За каждый завершённый опрос вы получаете награду. "
    "Отзывы сохраняются без имени и телефона и попадают в аналитическую панель отеля."
)

CHOOSE_BRANCH_TEXT = "Выберите, кто хочет оставить отзыв:"

CHILD_GREETING_TEXT = (
    "🧸 <b>Привет, мой друг!</b>\n\n"
    "Это я, Нэппи! Пожалуйста, оцени свою эмоцию, чтобы заработать наклейку!"
)

REMINDER_TEXT = "Пожалуйста, воспользуйтесь кнопками в сообщении выше."
STALE_BUTTON_TEXT = "Эта кнопка уже неактуальна. Отправьте /start, чтобы начать заново."
UNKNOWN_MESSAGE_TEXT = (
    "Не понял сообщение. Отправьте /start, чтобы выбрать опрос, "
    "или /family, чтобы привязать family_id."
)


def touchpoint_text(config: dict[str, Any], branch: str) -> str:
    if branch == "adult":
        return "<b>Что будем оценивать?</b>\n\nВыберите точку контакта."
    return "🧒 <b>Что будем оценивать?</b>\n\nВыберите, что тебе запомнилось."


def consent_text(config: dict[str, Any]) -> str:
    return f"{config['consent']['text']}\n\nПодтверждаете согласие?"


def rating_text(config: dict[str, Any], touchpoint: str) -> str:
    label = config["touchpoints"][touchpoint]
    return (
        f"<b>{label}</b>\n\n"
        "Оцените впечатление по шкале от 1 до 5, "
        "где 1 — всё плохо, 5 — всё отлично."
    )


def likes_text(config: dict[str, Any], touchpoint: str) -> str:
    label = config["touchpoints"][touchpoint]
    return (
        f"<b>{label}</b>\n\n"
        "<b>Что понравилось?</b>\n"
        "Выберите одну или несколько плашек и нажмите «Готово»."
    )


def improve_text(config: dict[str, Any], touchpoint: str) -> str:
    label = config["touchpoints"][touchpoint]
    return (
        f"<b>{label}</b>\n\n"
        "<b>Что стоит улучшить?</b>\n"
        "Выберите одну или несколько плашек и нажмите «Готово»."
    )


def comment_text(config: dict[str, Any], touchpoint: str) -> str:
    label = config["touchpoints"][touchpoint]
    max_length = config["branches"]["adult"]["comment_max_length"]
    return (
        f"<b>{label}</b>\n\n"
        "<b>Что можно улучшить?</b>\n"
        "Напишите комментарий одним сообщением "
        f"(до {max_length} символов) или нажмите «Пропустить».\n\n"
        "Комментарий необязателен."
    )


def child_emotion_text(config: dict[str, Any], touchpoint: str) -> str:
    label = config["touchpoints"][touchpoint]
    return (
        f"🧸 <b>{label}</b>\n\n"
        "Нэппи спрашивает: как тебе это впечатление?"
    )


def child_reasons_text(config: dict[str, Any], touchpoint: str) -> str:
    label = config["touchpoints"][touchpoint]
    return (
        f"🧸 <b>{label}</b>\n\n"
        "<b>Почему?</b>\n"
        "Выбери одну или несколько плашек, которые подходят, "
        "и нажми «Готово»."
    )


def adult_success_text(
    config: dict[str, Any], touchpoint: str, score: int
) -> str:
    label = config["touchpoints"][touchpoint]
    reward = config["rewards"]["adult"]["label"]
    return (
        "✅ <b>Спасибо! Отзыв сохранён.</b>\n\n"
        f"Точка контакта: <b>{label}</b>\n"
        f"Оценка: <b>{score} из 5</b>\n\n"
        f"Награда за участие: <b>{reward}</b>.\n\n"
        "Если захотите оценить ещё одну точку контакта, нажмите "
        "«Оценить повторно»."
    )


def child_success_text(
    config: dict[str, Any],
    touchpoint: str,
    score: int,
    sticker_count: int,
) -> str:
    label = config["touchpoints"][touchpoint]
    reward = config["rewards"]["child"]["label"]
    return (
        "🌟 <b>Ура! Нэппи запомнил настроение.</b>\n\n"
        f"Точка контакта: <b>{label}</b>\n"
        f"Настроение: <b>{score} из 3</b>\n\n"
        f"Ты получил(а) награду: <b>{reward}</b>.\n"
        f"Наклеек в альбоме эмоций: <b>{sticker_count}</b>.\n\n"
        "Сюрприз ждёт тебя в конце поездки!"
    )


def family_prompt_text(current_family_id: int | None = None) -> str:
    current = ""
    if current_family_id is not None:
        current = f"Сейчас привязан family_id: <b>{current_family_id}</b>.\n\n"
    return (
        "<b>Привязка family_id</b>\n\n"
        f"{current}"
        "Отправьте family_id одним сообщением — только цифры, например: "
        "<code>101</code>\n\n"
        "Он будет автоматически подставляться во все ваши следующие отзывы "
        "и позволит объединить их в семейном отчёте.\n\n"
        "Для отмены отправьте /cancel."
    )


FAMILY_INVALID_TEXT = (
    "Нужен только family_id из цифр, например: <code>101</code>.\n"
    "Попробуйте ещё раз или отправьте /cancel."
)


def family_success_text(family_id: int) -> str:
    return (
        f"✅ <b>family_id {family_id} привязан.</b>\n\n"
        "Теперь ваши отзывы будут попадать в семейный отчёт. "
        "Чтобы изменить family_id, снова отправьте /family.\n\n"
        "Чтобы оставить отзыв, отправьте /start."
    )


def comment_too_long_text(max_length: int) -> str:
    return (
        f"Комментарий получился длиннее {max_length} символов. "
        "Сократите его и отправьте ещё раз или нажмите «Пропустить»."
    )
