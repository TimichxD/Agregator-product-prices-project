"""Настройки внешних сервисов приложения."""

import os

try:
    from config_local import YANDEX_MAPS_API_KEY  # local file, not included in the archive
except ImportError:
    YANDEX_MAPS_API_KEY = os.getenv("YANDEX_MAPS_API_KEY", "")
