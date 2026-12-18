"""Одноразовая инициализация SQLite: схема + тестовые данные на 18.12.2026.

Запуск из папки bot:
    .venv\\Scripts\\python.exe init_db.py

Если в таблице feedback_events уже есть записи, скрипт ничего не добавляет
и не удаляет — живые данные бота остаются нетронутыми.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

BOT_DIR = Path(__file__).resolve().parent
if str(BOT_DIR) not in sys.path:
    sys.path.insert(0, str(BOT_DIR))

from app.config import load_config, resolve_db_path  # noqa: E402
from app.db import Database  # noqa: E402

TEST_DATE = "2026-12-18"


def _event(
    guest_id: int,
    family_id: int | None,
    author_type: str,
    touchpoint: str,
    score: int,
    tags: list[str],
    text: str,
    time: str,
    status: str,
    reward: str,
) -> dict[str, Any]:
    return {
        "guest_id": guest_id,
        "family_id": family_id,
        "author_type": author_type,
        "touchpoint": touchpoint,
        "emotion_score": score,
        "tags": tags,
        "text": text,
        "timestamp": f"{TEST_DATE}T{time}:00",
        "consent_flag": author_type == "child",
        "status": status,
        "reward": reward,
    }


SEED_EVENTS: list[dict[str, Any]] = [
    _event(1001, 101, "adult", "breakfast", 5, ["like_breakfast", "like_staff"], "Отличный омлет!", "09:00", "resolved", "10_points"),
    _event(1002, 101, "child", "quest", 3, ["tasty", "new_friends"], "", "11:30", "resolved", "sticker"),
    _event(1003, 102, "adult", "spa", 2, ["improve_noise"], "Было слишком шумно", "15:00", "new", "10_points"),
    _event(1004, 102, "child", "pool", 1, ["boring", "cold_water"], "Вода холодная", "16:20", "new", "sticker"),
    _event(1005, None, "adult", "reception", 4, ["like_staff"], "Быстро заселили", "14:00", "resolved", "10_points"),
    _event(1006, 103, "adult", "breakfast", 4, ["like_clean", "like_view"], "", "08:30", "resolved", "10_points"),
    _event(1007, 103, "child", "breakfast", 3, ["tasty"], "", "08:45", "resolved", "sticker"),
    _event(1008, 104, "adult", "spa", 5, ["like_spa", "like_quiet"], "Расслабляет", "18:00", "resolved", "10_points"),
    _event(1009, 105, "adult", "quest", 1, ["improve_queue"], "Долго ждали аниматора", "12:00", "in_progress", "10_points"),
    _event(1010, 105, "child", "quest", 1, ["boring", "long_wait"], "Скучно", "12:15", "new", "sticker"),
    _event(1011, None, "adult", "reception", 5, ["like_staff"], "", "15:30", "resolved", "10_points"),
    _event(1012, 106, "adult", "breakfast", 3, ["improve_temp"], "Кофе остыл", "09:10", "in_progress", "10_points"),
    _event(1013, 106, "child", "pool", 3, ["new_friends"], "", "11:00", "resolved", "sticker"),
    _event(1014, 107, "adult", "spa", 4, ["like_spa"], "", "17:00", "resolved", "10_points"),
    _event(1015, None, "adult", "breakfast", 2, ["improve_food"], "Мало фруктов", "08:20", "new", "10_points"),
    _event(1016, 108, "adult", "reception", 5, ["like_staff"], "", "14:00", "resolved", "10_points"),
    _event(1017, 108, "child", "quest", 3, ["tasty", "new_friends"], "", "15:00", "resolved", "sticker"),
    _event(1018, 109, "adult", "breakfast", 3, ["improve_noise"], "", "09:00", "in_progress", "10_points"),
    _event(1019, 109, "child", "breakfast", 3, ["tasty"], "", "09:15", "resolved", "sticker"),
    _event(1020, None, "adult", "spa", 4, ["like_quiet"], "Хорошо отдохнул", "19:00", "resolved", "10_points"),
    _event(1021, 110, "adult", "checkout", 5, ["like_clean", "like_staff"], "Всё понравилось, выезд быстрый", "19:30", "resolved", "10_points"),
    _event(1022, 110, "child", "animation", 3, ["fun_games", "want_more"], "", "19:45", "resolved", "sticker"),
    _event(1023, 111, "adult", "checkout", 2, ["improve_queue", "improve_wifi"], "Долго ждали документы, плохой Wi-Fi", "20:00", "in_progress", "10_points"),
    _event(1024, 111, "child", "pool", 1, ["cold_water", "noisy"], "", "20:15", "new", "sticker"),
    _event(1025, 112, "adult", "spa", 4, ["like_spa", "like_quiet"], "", "18:30", "resolved", "10_points"),
    _event(1026, 112, "child", "animation", 3, ["fun_quest", "new_friends", "want_more"], "", "18:45", "resolved", "sticker"),
    _event(1027, 113, "adult", "breakfast", 3, ["improve_wifi", "improve_noise"], "Шумно, но вкусно", "08:50", "in_progress", "10_points"),
    _event(1028, 113, "child", "breakfast", 1, ["not_tasty", "noisy"], "Каша невкусная", "09:05", "new", "sticker"),
    _event(1029, 114, "adult", "reception", 1, ["improve_queue", "improve_temp"], "Долго оформляли заселение, было душно", "13:00", "new", "10_points"),
    _event(1030, 114, "child", "quest", 2, ["boring", "long_wait"], "", "13:20", "in_progress", "sticker"),
]


def validate_seed(config: dict[str, Any]) -> None:
    touchpoints = config["touchpoints"]
    tags = config["tags"]
    reward_ids = {reward["id"] for reward in config["rewards"].values()}
    for row in SEED_EVENTS:
        if row["touchpoint"] not in touchpoints:
            raise ValueError(f"Неизвестная точка контакта в тестовых данных: {row['touchpoint']}")
        unknown_tags = [tag for tag in row["tags"] if tag not in tags]
        if unknown_tags:
            raise ValueError(f"Неизвестные теги в тестовых данных: {unknown_tags}")
        if row["reward"] not in reward_ids:
            raise ValueError(f"Неизвестная награда в тестовых данных: {row['reward']}")


def main() -> None:
    config = load_config()
    validate_seed(config)
    db = Database(resolve_db_path(config))
    db.initialize_schema()

    existing = db.count_events()
    if existing:
        print(
            f"В базе {db.path} уже есть записей: {existing}. "
            "Тестовые данные не добавлялись, существующие данные не изменены."
        )
        return

    for row in SEED_EVENTS:
        db.add_feedback(**row)

    print(f"База создана: {db.path}")
    print(f"Добавлено тестовых отзывов: {len(SEED_EVENTS)} (дата {TEST_DATE}).")


if __name__ == "__main__":
    main()
