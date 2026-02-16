from loguru import logger
from pathlib import Path
import random
import requests
from typing import List, Optional
import time

class ProxyManager:
    """Менеджер прокси для ротации и проверки"""

    def __init__(self, proxy_file: str = "proxies.txt"):
        self.proxy_file = Path(proxy_file)
        self.proxies: List[dict] = []
        self.current_index = 0
        self.failed_proxies = set()
        self.proxy_usage_count = {}

    def load_proxies(self) -> bool:
        """Загрузка прокси из файла"""
        try:
            if not self.proxy_file.exists():
                logger.warning(f"⚠️ Proxy file not found: {self.proxy_file}")
                self._create_sample_proxy_file()
                return False

            with open(self.proxy_file, 'r', encoding='utf-8') as f:
                lines = [line.strip() for line in f if line.strip() and not line.startswith('#')]

            if not lines:
                logger.error("❌ No proxies found in proxies.txt")
                return False

            # Парсинг прокси
            for line in lines:
                proxy_dict = self._parse_proxy(line)
                if proxy_dict:
                    self.proxies.append(proxy_dict)
                    self.proxy_usage_count[proxy_dict['raw']] = 0

            logger.info(f"✅ Loaded {len(self.proxies)} proxy/proxies")
            return len(self.proxies) > 0

        except Exception as e:
            logger.error(f"❌ Failed to load proxies: {e}")
            return False

    def _parse_proxy(self, proxy_string: str) -> Optional[dict]:
        """
        Парсинг строки прокси в словарь
        Поддерживаемые форматы:
        - host:port
        - protocol://host:port
        - host:port:username:password
        - protocol://username:password@host:port
        """
        try:
            proxy_string = proxy_string.strip()
            protocol = "http"  # По умолчанию

            # Формат: protocol://username:password@host:port
            if '://' in proxy_string and '@' in proxy_string:
                protocol = proxy_string.split('://')[0]
                rest = proxy_string.split('://')[1]
                auth, server = rest.split('@')
                username, password = auth.split(':')
                host, port = server.split(':')

                return {
                    "server": f"{protocol}://{host}:{port}",
                    "username": username,
                    "password": password,
                    "protocol": protocol,
                    "raw": proxy_string
                }

            # Формат: host:port:username:password
            elif proxy_string.count(':') == 3:
                parts = proxy_string.split(':')
                host, port, username, password = parts

                return {
                    "server": f"http://{host}:{port}",
                    "username": username,
                    "password": password,
                    "protocol": "http",
                    "raw": proxy_string,
                    # Альтернативный SOCKS5 вариант
                    "alt_server": f"socks5://{host}:{port}",
                    "has_alternative": True
                }

            # Формат: protocol://host:port
            elif '://' in proxy_string:
                protocol = proxy_string.split('://')[0]
                return {
                    "server": proxy_string,
                    "username": None,
                    "password": None,
                    "protocol": protocol,
                    "raw": proxy_string
                }

            # Формат: host:port
            elif ':' in proxy_string:
                host, port = proxy_string.split(':')
                return {
                    "server": f"http://{host}:{port}",
                    "username": None,
                    "password": None,
                    "protocol": "http",
                    "raw": proxy_string,
                    # Альтернативный SOCKS5 вариант
                    "alt_server": f"socks5://{host}:{port}",
                    "has_alternative": True
                }

            else:
                logger.warning(f"⚠️ Invalid proxy format: {proxy_string}")
                return None

        except Exception as e:
            logger.warning(f"⚠️ Failed to parse proxy '{proxy_string}': {e}")
            return None

    def check_proxy(self, proxy: dict, timeout: int = 30) -> bool:
        """Упрощенная проверка прокси"""
        try:
            test_url = "http://httpbin.org/ip"

            proxies = {
                "http": proxy["server"],
                "https": proxy["server"]
            }

            if proxy.get("username") and proxy.get("password"):
                auth_server = proxy["server"].replace("://", f"://{proxy['username']}:{proxy['password']}@")
                proxies = {
                    "http": auth_server,
                    "https": auth_server
                }

            response = requests.get(
                test_url,
                proxies=proxies,
                timeout=timeout,
                allow_redirects=True
            )

            if response.status_code == 200:
                logger.success(f"✅ Proxy verified: {proxy['raw']}")
                return True
            else:
                logger.warning(f"⚠️ Proxy check inconclusive: {proxy['raw']}")
                return True  # Все равно пробуем

        except Exception as e:
            logger.warning(f"⚠️ Proxy check failed: {proxy['raw']} - will try anyway")
            return True

    def get_next_proxy(self, check: bool = False) -> Optional[dict]:
        """Получение следующего прокси"""
        if not self.proxies:
            logger.error("❌ No proxies available")
            return None

        attempts = 0
        max_attempts = len(self.proxies) * 2

        while attempts < max_attempts:
            proxy = self.proxies[self.current_index]
            self.current_index = (self.current_index + 1) % len(self.proxies)

            if proxy['raw'] in self.failed_proxies:
                attempts += 1
                continue

            if check:
                self.check_proxy(proxy)

            self.proxy_usage_count[proxy['raw']] += 1
            return proxy

        if self.failed_proxies:
            logger.warning("⚠️ All proxies marked as failed, resetting...")
            self.reset_failed_proxies()
            return self.get_next_proxy(check=False)

        logger.error("❌ No available proxies")
        return None

    def get_random_proxy(self, check: bool = False) -> Optional[dict]:
        """Получение случайного прокси"""
        if not self.proxies:
            logger.error("❌ No proxies available")
            return None

        available_proxies = [p for p in self.proxies if p['raw'] not in self.failed_proxies]

        if not available_proxies:
            logger.warning("⚠️ No available proxies, resetting...")
            self.reset_failed_proxies()
            available_proxies = self.proxies

        proxy = random.choice(available_proxies)

        if check:
            self.check_proxy(proxy)

        self.proxy_usage_count[proxy['raw']] += 1
        return proxy

    def get_alternative_proxy(self, proxy: dict) -> Optional[dict]:
        """Получить альтернативный вариант прокси (SOCKS5 вместо HTTP)"""
        if proxy.get('has_alternative'):
            alt_proxy = proxy.copy()
            alt_proxy['server'] = proxy.get('alt_server', proxy['server'])
            alt_proxy['protocol'] = 'socks5' if 'socks5' in alt_proxy['server'] else 'http'
            logger.info(f"🔄 Trying alternative protocol: {alt_proxy['protocol']}")
            return alt_proxy
        return None

    def mark_proxy_failed(self, proxy: dict):
        """Пометить прокси как неудачный"""
        if proxy:
            self.failed_proxies.add(proxy['raw'])
            logger.warning(f"⚠️ Proxy marked as failed: {proxy['raw']}")

    def mark_proxy_working(self, proxy: dict):
        """Пометить прокси как рабочий"""
        if proxy and proxy['raw'] in self.failed_proxies:
            self.failed_proxies.discard(proxy['raw'])
            logger.success(f"✅ Proxy marked as working: {proxy['raw']}")

    def reset_failed_proxies(self):
        """Сброс списка неудачных прокси"""
        self.failed_proxies.clear()
        logger.info("🔄 Failed proxies list reset")

    def get_proxy_for_playwright(self, proxy: dict) -> dict:
        """Форматирование прокси для Playwright"""
        proxy_config = {
            "server": proxy["server"]
        }

        if proxy.get("username") and proxy.get("password"):
            proxy_config["username"] = proxy["username"]
            proxy_config["password"] = proxy["password"]

        return proxy_config

    def get_statistics(self) -> dict:
        """Получение статистики"""
        return {
            "total_proxies": len(self.proxies),
            "failed_proxies": len(self.failed_proxies),
            "working_proxies": len(self.proxies) - len(self.failed_proxies),
            "usage_count": self.proxy_usage_count
        }

    def _create_sample_proxy_file(self):
        """Создание образца файла proxies.txt"""
        sample_content = """# Формат прокси (один прокси на строку):
# 
# Поддерживаемые форматы:
# 1. host:port:username:password
# 2. http://username:password@host:port
# 3. socks5://username:password@host:port
# 4. host:port (без авторизации)
#
# Примеры:
# 170.168.240.14:8080:DETLKQXI6:ohikpcea
# http://DETLKQXI6:ohikpcea@170.168.240.14:8080
# socks5://DETLKQXI6:ohikpcea@170.168.240.14:8080
# 192.168.1.1:8080
#
# Добавьте свои прокси ниже:

"""
        try:
            with open(self.proxy_file, 'w', encoding='utf-8') as f:
                f.write(sample_content)
            logger.info(f"✅ Sample proxies.txt created")
        except Exception as e:
            logger.error(f"❌ Failed to create sample file: {e}")