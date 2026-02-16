import os
from pathlib import Path

# Директории
BASE_DIR = Path(__file__).parent
RESULTS_DIR = BASE_DIR / "results"
COOKIES_DIR = RESULTS_DIR / "cookies"

# Создание директорий
RESULTS_DIR.mkdir(exist_ok=True)
COOKIES_DIR.mkdir(exist_ok=True)

# Настройки IMAP
IMAP_CONFIG = {
    "host": "secureimap.t-online.de",
    "port": 993,
    "timeout": 30
}

# Настройки браузера
BROWSER_CONFIG = {
    "headless": False,
    "timeout": 120000,  # 2 минуты для медленных прокси
    "slow_mo": 200,
    "navigation_timeout": 120000,  # 2 минуты для навигации
}

# URL-адреса
URLS = {
    "password_reset": "https://www.kleinanzeigen.de/m-passwort-vergessen.html",
    "login": "https://www.kleinanzeigen.de/m-einloggen.html"
}

# Настройки ожидания письма
EMAIL_CHECK = {
    "max_attempts": 60,
    "check_interval": 5,
    "sender": "noreply@kleinanzeigen.de"
}

# Настройки прокси
PROXY_CONFIG = {
    "enabled": True,
    "rotation_mode": "round_robin",
    "check_before_use": False,
    "skip_failed": True,
    "max_retries": 5,
    "connection_timeout": 120000,  # 2 минуты на соединение
}