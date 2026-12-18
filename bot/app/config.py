from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

BOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = BOT_DIR / "config" / "bot_config.json"


class ConfigError(RuntimeError):
    """Конфигурация неполная или содержит ссылки на неизвестные значения."""


def load_env_file(path: Path | None = None) -> None:
    """Читает .env без python-dotenv.

    Уже заданные переменные окружения не перезаписываются.
    """
    env_path = path or BOT_DIR / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key.removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


def get_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Не задана переменная окружения {name}")
    return value


def get_config_path() -> Path:
    override = os.getenv("BOT_CONFIG_PATH")
    return Path(override).expanduser().resolve() if override else DEFAULT_CONFIG_PATH


def load_config(path: Path | None = None) -> dict[str, Any]:
    config_path = path or get_config_path()
    try:
        with config_path.open("r", encoding="utf-8") as file:
            config = json.load(file)
    except FileNotFoundError as exc:
        raise ConfigError(f"Не найден файл конфигурации: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Ошибка JSON в {config_path}: {exc}") from exc
    if not isinstance(config, dict):
        raise ConfigError("Корень конфигурации должен быть JSON-объектом")
    validate_config(config)
    return config


def validate_config(config: dict[str, Any]) -> None:
    required = (
        "storage",
        "bot",
        "consent",
        "labels",
        "rewards",
        "touchpoints",
        "tags",
        "branches",
    )
    missing = [key for key in required if key not in config]
    if missing:
        raise ConfigError(f"В конфигурации нет разделов: {', '.join(missing)}")

    if not config["bot"].get("child_greeting_image"):
        raise ConfigError(
            "В bot.child_greeting_image нужно указать путь к картинке Нэппи "
            "(относительно папки bot)"
        )

    touchpoints = config["touchpoints"]
    tags = config["tags"]
    branches = config["branches"]
    rewards = config["rewards"]
    labels = config["labels"]

    for name in ("adult", "child"):
        if name not in branches:
            raise ConfigError(f"В branches отсутствует ветка {name}")
        if name not in rewards:
            raise ConfigError(f"В rewards отсутствует ветка {name}")
        if not rewards[name].get("id") or not rewards[name].get("label"):
            raise ConfigError(f"У награды {name} должны быть id и label")

    if not labels.get("author_type", {}).get("adult") or not labels.get("author_type", {}).get("child"):
        raise ConfigError("В labels.author_type нужны подписи adult и child")
    if not labels.get("status"):
        raise ConfigError("В labels.status нет подписей статусов")

    for branch_name, branch in branches.items():
        branch_touchpoints = branch.get("touchpoints", [])
        if not branch_touchpoints:
            raise ConfigError(f"У ветки {branch_name} не заданы точки контакта")
        for touchpoint in branch_touchpoints:
            if touchpoint not in touchpoints:
                raise ConfigError(f"Неизвестная точка контакта {touchpoint!r} в ветке {branch_name}")

    adult = branches["adult"]
    if not adult.get("rating"):
        raise ConfigError("Для взрослой ветки не задана шкала rating")
    for field in ("like_tags", "improve_tags"):
        group = adult.get(field, [])
        if not group:
            raise ConfigError(f"Для взрослой ветки не задан список {field}")
        for tag in group:
            if tag not in tags:
                raise ConfigError(f"Неизвестный тег {tag!r} в ветке adult")

    child = branches["child"]
    if not child.get("emotions"):
        raise ConfigError("Для детской ветки не заданы эмоции emotions")
    for emotion in child["emotions"]:
        score = str(emotion["score"])
        reasons = child.get("reasons", {}).get(score, [])
        if not reasons:
            raise ConfigError(f"Для детской эмоции {score} не заданы причины")
        for tag in reasons:
            if tag not in tags:
                raise ConfigError(f"Неизвестный тег {tag!r} в причинах детской ветки")


def resolve_db_path(config: dict[str, Any] | None = None) -> Path:
    override = os.getenv("FEEDBACK_DB_PATH")
    if override:
        return Path(override).expanduser().resolve()
    cfg = config or load_config()
    raw_path = Path(cfg["storage"]["sqlite_path"])
    return raw_path.resolve() if raw_path.is_absolute() else (BOT_DIR / raw_path).resolve()


def now_iso() -> str:
    """Локальное время в формате, который понимает pandas/Streamlit."""
    return datetime.now().replace(microsecond=0).isoformat(timespec="seconds")


@dataclass(frozen=True)
class RuntimeSettings:
    bot_token: str
    redis_url: str
    db_path: Path
    config: dict[str, Any]


def load_runtime_settings() -> RuntimeSettings:
    load_env_file()
    config = load_config()
    return RuntimeSettings(
        bot_token=get_env("BOT_TOKEN"),
        redis_url=get_env("REDIS_URL"),
        db_path=resolve_db_path(config),
        config=config,
    )
