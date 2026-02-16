import random
import string
import re
import json
import base64
from loguru import logger
from datetime import datetime

def generate_strong_password(length=16):
    """Генерация сложного пароля"""
    uppercase = random.choices(string.ascii_uppercase, k=3)
    lowercase = random.choices(string.ascii_lowercase, k=5)
    digits = random.choices(string.digits, k=4)
    special = random.choices("!@#$%^&*", k=4)

    all_chars = uppercase + lowercase + digits + special
    random.shuffle(all_chars)

    return ''.join(all_chars)

def extract_reset_link(email_body):
    """Извлечение ссылки для сброса пароля"""
    patterns = [
        r'https://www\.kleinanzeigen\.de/m-passwort-aendern\.html\?[^\s<>"]+',
        r'https://www\.kleinanzeigen\.de/[^\s<>"]*passwort[^\s<>"]+',
    ]

    for pattern in patterns:
        match = re.search(pattern, email_body, re.IGNORECASE)
        if match:
            return match.group(0)

    return None

def save_cookies_json(cookies, email, output_dir):
    """Сохранение cookies в JSON формате"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{email.replace('@', '_')}_{timestamp}.json"
    filepath = output_dir / filename

    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(cookies, f, indent=2)

    logger.info(f"Cookies saved: {filepath}")
    return str(filepath)

def save_cookies_netscape(cookies, email, output_dir):
    """Сохранение cookies в формате Netscape"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{email.replace('@', '_')}_{timestamp}.txt"
    filepath = output_dir / filename

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write("# Netscape HTTP Cookie File\n")
        for cookie in cookies:
            domain = cookie.get('domain', '')
            flag = 'TRUE' if domain.startswith('.') else 'FALSE'
            path = cookie.get('path', '/')
            secure = 'TRUE' if cookie.get('secure', False) else 'FALSE'
            expiration = str(int(cookie.get('expires', 0)))
            name = cookie.get('name', '')
            value = cookie.get('value', '')

            f.write(f"{domain}\t{flag}\t{path}\t{secure}\t{expiration}\t{name}\t{value}\n")

    logger.info(f"Cookies saved (Netscape): {filepath}")
    return str(filepath)

def log_result(email, new_password, cookies_path, status="SUCCESS"):
    """Запись результата в лог"""
    from config import RESULTS_DIR

    result_line = f"{email}:{new_password}:{cookies_path}:{status}\n"

    with open(RESULTS_DIR / "results.txt", 'a', encoding='utf-8') as f:
        f.write(result_line)

    logger.info(f"Result logged: {status} - {email}")