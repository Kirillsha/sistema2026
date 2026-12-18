from __future__ import annotations

from io import BytesIO
from pathlib import Path

from maxapi.types import InputMediaBuffer


def load_max_image(path: Path) -> InputMediaBuffer:
    """Готовит локальное изображение к отправке в MAX.

    MAX не указывает WebP среди поддерживаемых форматов изображений,
    поэтому WebP при чтении перекодируется в PNG. Остальные форматы
    отправляются как есть.
    """
    if not path.is_file():
        raise FileNotFoundError(f"Не найден файл изображения: {path}")

    if path.suffix.lower() == ".webp":
        try:
            from PIL import Image
        except ImportError as exc:  # pragma: no cover - зависит от окружения
            raise RuntimeError(
                "Для отправки WebP нужна библиотека Pillow. "
                "Установите зависимости из bot/requirements.txt."
            ) from exc

        with Image.open(path) as image:
            buffer = BytesIO()
            image.save(buffer, format="PNG")
        return InputMediaBuffer(buffer=buffer.getvalue(), filename=f"{path.stem}.png")

    return InputMediaBuffer(buffer=path.read_bytes(), filename=path.name)
