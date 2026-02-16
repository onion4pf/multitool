from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout, Error as PlaywrightError
from loguru import logger
from fake_useragent import UserAgent
import time
import json
from pathlib import Path
from config import BROWSER_CONFIG, URLS
from utils import generate_strong_password

class BrowserAutomation:
    def __init__(self, proxy_dict=None):
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.proxy_dict = proxy_dict

    def start(self, try_alternative=False):
        """Запуск браузера с прокси"""
        try:
            self.playwright = sync_playwright().start()

            launch_options = {
                "headless": BROWSER_CONFIG['headless'],
                "args": [
                    '--disable-blink-features=AutomationControlled',
                    '--disable-dev-shm-usage',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-web-security',
                    '--disable-features=IsolateOrigins,site-per-process',
                    '--ignore-certificate-errors',
                    '--ignore-certificate-errors-spki-list',
                    '--disable-gpu',
                    '--disable-software-rasterizer',
                ],
                "timeout": 120000,  # 2 минуты на запуск
            }

            # Прокси на уровне браузера
            if self.proxy_dict:
                # Если try_alternative=True, пробуем альтернативный протокол
                if try_alternative and self.proxy_dict.get('has_alternative'):
                    proxy_server = self.proxy_dict.get('alt_server', self.proxy_dict['server'])
                    logger.info(f"🔄 Trying alternative proxy protocol: {proxy_server}")
                else:
                    proxy_server = self.proxy_dict['server']

                proxy_config = {
                    "server": proxy_server
                }

                if self.proxy_dict.get("username") and self.proxy_dict.get("password"):
                    proxy_config["username"] = self.proxy_dict["username"]
                    proxy_config["password"] = self.proxy_dict["password"]

                launch_options["proxy"] = proxy_config
                logger.info(f"🌐 Using proxy: {self.proxy_dict.get('raw', proxy_server)}")
                logger.info(f"🔌 Protocol: {self.proxy_dict.get('protocol', 'unknown')}")
            else:
                logger.warning("⚠️ No proxy configured")

            # Запуск браузера
            logger.info("⏳ Launching browser (this may take up to 2 minutes with slow proxy)...")
            self.browser = self.playwright.chromium.launch(**launch_options)

            # Создание контекста с антидетект настройками
            ua = UserAgent()
            context_options = {
                "user_agent": ua.random,
                "viewport": {'width': 1920, 'height': 1080},
                "locale": 'de-DE',
                "timezone_id": 'Europe/Berlin',
                "permissions": ['geolocation'],
                "geolocation": {"latitude": 52.520008, "longitude": 13.404954},
                "color_scheme": 'light',
                "ignore_https_errors": True,
                "bypass_csp": True,
                "java_script_enabled": True,
            }

            self.context = self.browser.new_context(**context_options)

            # Установка таймаутов
            self.context.set_default_timeout(BROWSER_CONFIG['timeout'])
            self.context.set_default_navigation_timeout(BROWSER_CONFIG['navigation_timeout'])

            # Антидетект скрипты
            self.context.add_init_script("""
                // Удаление webdriver
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });

                // Chrome объект
                window.chrome = {
                    runtime: {},
                    loadTimes: function() {},
                    csi: function() {},
                    app: {}
                };

                // Плагины
                Object.defineProperty(navigator, 'plugins', {
                    get: () => [1, 2, 3, 4, 5]
                });

                // Языки
                Object.defineProperty(navigator, 'languages', {
                    get: () => ['de-DE', 'de', 'en-US', 'en']
                });

                // Permissions
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                        Promise.resolve({ state: Notification.permission }) :
                        originalQuery(parameters)
                );

                // WebGL
                const getParameter = WebGLRenderingContext.prototype.getParameter;
                WebGLRenderingContext.prototype.getParameter = function(parameter) {
                    if (parameter === 37445) return 'Intel Inc.';
                    if (parameter === 37446) return 'Intel Iris OpenGL Engine';
                    return getParameter.apply(this, [parameter]);
                };
            """)

            self.page = self.context.new_page()

            # Установка таймаутов для страницы
            self.page.set_default_timeout(BROWSER_CONFIG['timeout'])
            self.page.set_default_navigation_timeout(BROWSER_CONFIG['navigation_timeout'])

            # Загрузка cookies
            self.load_consent_cookies()

            # Проверка прокси (необязательно)
            if self.proxy_dict:
                self._check_proxy_ip()

            logger.success("✅ Browser started successfully")
            return True

        except Exception as e:
            logger.error(f"❌ Browser start failed: {e}")
            self._cleanup()
            return False

    def _check_proxy_ip(self):
        """Проверка IP через прокси (необязательная)"""
        try:
            logger.info("🔍 Checking proxy IP...")

            # Используем простой сервис без HTTPS
            self.page.goto("http://httpbin.org/ip", timeout=20000, wait_until="load")
            time.sleep(2)

            content = self.page.content()
            if "origin" in content.lower():
                try:
                    text = self.page.locator('body').inner_text(timeout=5000)
                    logger.success(f"🌐 Proxy IP info: {text[:100]}")
                except:
                    logger.info("🌐 Proxy connected (IP check completed)")
            else:
                logger.info("🌐 Proxy connected")

        except Exception as e:
            logger.warning(f"⚠️ Could not verify proxy IP (this is OK): {str(e)[:100]}")

    def handle_cookie_consent(self):
        """Обработка cookie consent баннера"""
        try:
            logger.info("🍪 Handling cookie consent...")

            # Ждем загрузку страницы
            time.sleep(2)

            consent_selectors = [
                'button:has-text("Alle akzeptieren")',
                'button:has-text("Akzeptieren")',
                'button:has-text("Zustimmen")',
                'button:has-text("Einverstanden")',
                'button[id*="accept"]',
                'button[class*="accept"]',
                'button[id*="consent"]',
                'button[class*="consent"]',
                '#gdpr-banner-accept',
                '.gdpr-accept-button',
                'button[data-testid*="accept"]',
                'button[data-cy*="accept"]',
            ]

            for selector in consent_selectors:
                try:
                    element = self.page.locator(selector).first
                    if element.is_visible(timeout=3000):
                        element.click(timeout=5000)
                        logger.success(f"✅ Cookie consent accepted: {selector}")
                        time.sleep(2)
                        self.save_consent_cookies()
                        return True
                except:
                    continue

            logger.info("ℹ️ No cookie consent banner found or already accepted")
            return True

        except Exception as e:
            logger.warning(f"⚠️ Cookie consent error: {e}")
            return True

    def save_consent_cookies(self):
        """Сохранение cookies"""
        try:
            cookies = self.context.cookies()
            cookie_file = Path('consent_cookies.json')
            with open(cookie_file, 'w', encoding='utf-8') as f:
                json.dump(cookies, f, indent=2)
            logger.info("✅ Cookies saved")
        except Exception as e:
            logger.warning(f"⚠️ Cookie save failed: {e}")

    def load_consent_cookies(self):
        """Загрузка сохраненных cookies"""
        try:
            cookie_file = Path('consent_cookies.json')
            if cookie_file.exists():
                with open(cookie_file, 'r', encoding='utf-8') as f:
                    cookies = json.load(f)
                self.context.add_cookies(cookies)
                logger.info("✅ Cookies loaded")
                return True
            return False
        except Exception as e:
            logger.warning(f"⚠️ Cookie load failed: {e}")
            return False

    def request_password_reset(self, email):
        """Запрос на сброс пароля"""
        max_attempts = 3

        for attempt in range(max_attempts):
            try:
                logger.info(f"🔄 Requesting password reset (attempt {attempt + 1}/{max_attempts}): {email}")

                # Переход на страницу с увеличенным таймаутом
                try:
                    self.page.goto(
                        URLS['password_reset'],
                        timeout=60000,
                        wait_until="domcontentloaded"
                    )
                except PlaywrightTimeout:
                    logger.warning("⚠️ Page load timeout, but continuing...")

                time.sleep(3)

                # Обработка cookie consent
                self.handle_cookie_consent()

                # Ждем появления поля email
                logger.info("⏳ Waiting for email input field...")
                try:
                    self.page.wait_for_selector('input[name="email"]', timeout=20000, state="visible")
                except PlaywrightTimeout:
                    logger.error("❌ Email input not found")
                    if attempt < max_attempts - 1:
                        logger.info("🔄 Retrying...")
                        time.sleep(3)
                        continue
                    else:
                        self.page.screenshot(path="error_no_email_field.png")
                        return False

                # Заполнение email
                logger.info("✍️ Filling email...")
                self.page.fill('input[name="email"]', email, timeout=10000)
                time.sleep(2)

                # Поиск и клик по кнопке отправки
                submit_selectors = [
                    'button[type="submit"]',
                    'button:has-text("Senden")',
                    'button:has-text("Absenden")',
                    'button:has-text("Weiter")',
                    'input[type="submit"]',
                ]

                submitted = False
                for selector in submit_selectors:
                    try:
                        element = self.page.locator(selector).first
                        if element.is_visible(timeout=3000):
                            logger.info(f"🖱️ Clicking submit button: {selector}")
                            element.click(timeout=10000)
                            submitted = True
                            break
                    except:
                        continue

                if not submitted:
                    logger.error("❌ Submit button not found")
                    if attempt < max_attempts - 1:
                        logger.info("🔄 Retrying...")
                        time.sleep(3)
                        continue
                    else:
                        self.page.screenshot(path="error_no_submit.png")
                        return False

                # Ждем отправки
                time.sleep(5)

                logger.success("✅ Password reset requested successfully")
                return True

            except PlaywrightError as e:
                logger.warning(f"⚠️ Playwright error on attempt {attempt + 1}: {str(e)[:200]}")
                if attempt < max_attempts - 1:
                    logger.info("🔄 Retrying...")
                    time.sleep(5)
                    continue
                else:
                    try:
                        self.page.screenshot(path="error_password_reset_request.png")
                    except:
                        pass
                    return False

            except Exception as e:
                logger.error(f"❌ Error on attempt {attempt + 1}: {str(e)[:200]}")
                if attempt < max_attempts - 1:
                    logger.info("🔄 Retrying...")
                    time.sleep(5)
                    continue
                else:
                    try:
                        self.page.screenshot(path="error_password_reset_request.png")
                    except:
                        pass
                    return False

        return False

    def reset_password(self, reset_link):
        """Сброс пароля по ссылке"""
        max_attempts = 3

        for attempt in range(max_attempts):
            try:
                new_password = generate_strong_password()
                logger.info(f"🔑 Resetting password (attempt {attempt + 1}/{max_attempts})")

                # Переход по ссылке сброса
                try:
                    self.page.goto(reset_link, timeout=60000, wait_until="domcontentloaded")
                except PlaywrightTimeout:
                    logger.warning("⚠️ Page load timeout, but continuing...")

                time.sleep(3)
                self.handle_cookie_consent()

                # Ждем поле пароля
                logger.info("⏳ Waiting for password field...")
                try:
                    self.page.wait_for_selector('input[name="password"]', timeout=20000, state="visible")
                except PlaywrightTimeout:
                    logger.error("❌ Password field not found")
                    if attempt < max_attempts - 1:
                        logger.info("🔄 Retrying...")
                        time.sleep(3)
                        continue
                    else:
                        self.page.screenshot(path="error_no_password_field.png")
                        return None

                # Заполнение нового пароля
                logger.info("✍️ Filling new password...")
                self.page.fill('input[name="password"]', new_password, timeout=10000)
                time.sleep(1)

                # Поиск поля подтверждения пароля
                confirm_selectors = [
                    'input[name="password_confirmation"]',
                    'input[name="passwordConfirmation"]',
                    'input[name="password_repeat"]',
                    'input[name="confirmPassword"]',
                ]

                for selector in confirm_selectors:
                    try:
                        if self.page.locator(selector).first.is_visible(timeout=2000):
                            self.page.fill(selector, new_password, timeout=10000)
                            logger.info(f"✍️ Password confirmation filled: {selector}")
                            break
                    except:
                        continue

                time.sleep(2)

                # Клик по кнопке сохранения
                submit_selectors = [
                    'button[type="submit"]',
                    'button:has-text("Speichern")',
                    'button:has-text("Bestätigen")',
                    'button:has-text("Ändern")',
                ]

                submitted = False
                for selector in submit_selectors:
                    try:
                        element = self.page.locator(selector).first
                        if element.is_visible(timeout=3000):
                            logger.info(f"🖱️ Clicking save button: {selector}")
                            element.click(timeout=10000)
                            submitted = True
                            break
                    except:
                        continue

                if not submitted:
                    logger.error("❌ Save button not found")
                    if attempt < max_attempts - 1:
                        logger.info("🔄 Retrying...")
                        time.sleep(3)
                        continue
                    else:
                        self.page.screenshot(path="error_no_save_button.png")
                        return None

                time.sleep(5)

                logger.success("✅ Password changed successfully")
                return new_password

            except Exception as e:
                logger.error(f"❌ Error on attempt {attempt + 1}: {str(e)[:200]}")
                if attempt < max_attempts - 1:
                    logger.info("🔄 Retrying...")
                    time.sleep(5)
                    continue
                else:
                    try:
                        self.page.screenshot(path="error_reset_password.png")
                    except:
                        pass
                    return None

        return None

    def login(self, email, password):
        """Авторизация"""
        max_attempts = 3

        for attempt in range(max_attempts):
            try:
                logger.info(f"🔐 Logging in (attempt {attempt + 1}/{max_attempts}): {email}")

                try:
                    self.page.goto(URLS['login'], timeout=60000, wait_until="domcontentloaded")
                except PlaywrightTimeout:
                    logger.warning("⚠️ Page load timeout, but continuing...")

                time.sleep(3)
                self.handle_cookie_consent()

                # Ждем поле логина
                logger.info("⏳ Waiting for login field...")
                try:
                    self.page.wait_for_selector('input[name="login"]', timeout=20000, state="visible")
                except PlaywrightTimeout:
                    logger.error("❌ Login field not found")
                    if attempt < max_attempts - 1:
                        logger.info("🔄 Retrying...")
                        time.sleep(3)
                        continue
                    else:
                        self.page.screenshot(path="error_no_login_field.png")
                        return False

                # Заполнение email
                logger.info("✍️ Filling login...")
                self.page.fill('input[name="login"]', email, timeout=10000)
                time.sleep(1)

                # Заполнение пароля
                password_selectors = [
                    'input[name="password"]',
                    'input[type="password"]',
                ]

                password_filled = False
                for selector in password_selectors:
                    try:
                        if self.page.locator(selector).first.is_visible(timeout=2000):
                            self.page.fill(selector, password, timeout=10000)
                            password_filled = True
                            logger.info(f"✍️ Password filled: {selector}")
                            break
                    except:
                        continue

                if not password_filled:
                    logger.error("❌ Password field not found")
                    if attempt < max_attempts - 1:
                        logger.info("🔄 Retrying...")
                        time.sleep(3)
                        continue
                    else:
                        self.page.screenshot(path="error_no_password_login.png")
                        return False

                time.sleep(2)

                # Клик по кнопке входа
                submit_selectors = [
                    'button[type="submit"]',
                    'button:has-text("Einloggen")',
                    'button:has-text("Anmelden")',
                    'button:has-text("Login")',
                ]

                submitted = False
                for selector in submit_selectors:
                    try:
                        element = self.page.locator(selector).first
                        if element.is_visible(timeout=3000):
                            logger.info(f"🖱️ Clicking login button: {selector}")
                            element.click(timeout=10000)
                            submitted = True
                            break
                    except:
                        continue

                if not submitted:
                    logger.error("❌ Login button not found")
                    if attempt < max_attempts - 1:
                        logger.info("🔄 Retrying...")
                        time.sleep(3)
                        continue
                    else:
                        self.page.screenshot(path="error_no_login_button.png")
                        return False

                # Ждем завершения входа
                time.sleep(7)

                # Проверка успешности входа
                current_url = self.page.url.lower()
                if "einloggen" not in current_url and "login" not in current_url:
                    logger.success("✅ Login successful")
                    return True
                else:
                    logger.warning("⚠️ Still on login page")
                    if attempt < max_attempts - 1:
                        logger.info("🔄 Retrying...")
                        time.sleep(3)
                        continue
                    else:
                        self.page.screenshot(path="error_login_failed.png")
                        return False

            except Exception as e:
                logger.error(f"❌ Error on attempt {attempt + 1}: {str(e)[:200]}")
                if attempt < max_attempts - 1:
                    logger.info("🔄 Retrying...")
                    time.sleep(5)
                    continue
                else:
                    try:
                        self.page.screenshot(path="error_login.png")
                    except:
                        pass
                    return False

        return False

    def get_cookies(self):
        """Получение cookies"""
        try:
            cookies = self.context.cookies()
            logger.info(f"🍪 Extracted {len(cookies)} cookies")
            return cookies
        except Exception as e:
            logger.error(f"❌ Cookie extraction failed: {e}")
            return []

    def _cleanup(self):
        """Очистка ресурсов"""
        try:
            if self.page:
                self.page.close()
        except:
            pass

        try:
            if self.context:
                self.context.close()
        except:
            pass

        try:
            if self.browser:
                self.browser.close()
        except:
            pass

        try:
            if self.playwright:
                self.playwright.stop()
        except:
            pass

    def close(self):
        """Закрытие браузера"""
        self._cleanup()
        logger.info("Browser closed")