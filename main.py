from loguru import logger
from pathlib import Path
import sys
import chardet
import time
from config import BASE_DIR, COOKIES_DIR, RESULTS_DIR, PROXY_CONFIG
from email_handler import EmailHandler
from browser_automation import BrowserAutomation
from proxy_manager import ProxyManager
from utils import save_cookies_json, save_cookies_netscape, log_result

# Настройка логирования
logger.add(
    RESULTS_DIR / "app.log",
    rotation="10 MB",
    retention="7 days",
    level="INFO"
)

def detect_file_encoding(file_path):
    """Автоматическое определение кодировки файла"""
    try:
        with open(file_path, 'rb') as f:
            raw_data = f.read()

        result = chardet.detect(raw_data)
        encoding = result['encoding']
        confidence = result['confidence']

        logger.info(f"📝 Detected encoding: {encoding} (confidence: {confidence:.2%})")

        if not encoding or confidence < 0.7:
            logger.warning("⚠️ Low confidence, trying common encodings...")
            for enc in ['utf-8', 'utf-8-sig', 'cp1251', 'windows-1251', 'latin-1', 'iso-8859-1']:
                try:
                    with open(file_path, 'r', encoding=enc) as f:
                        f.read()
                    logger.info(f"✅ Successfully opened with: {enc}")
                    return enc
                except:
                    continue

        return encoding if encoding else 'utf-8'

    except Exception as e:
        logger.warning(f"⚠️ Encoding detection failed: {e}")
        return 'utf-8'

def read_accounts_file(file_path):
    """Чтение файла аккаунтов"""
    try:
        encoding = detect_file_encoding(file_path)

        accounts = []
        with open(file_path, 'r', encoding=encoding, errors='ignore') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()

                if not line or line.startswith('#'):
                    continue

                if ':' not in line:
                    logger.warning(f"⚠️ Invalid format on line {line_num}: {line[:50]}")
                    continue

                accounts.append(line)

        logger.info(f"✅ Loaded {len(accounts)} account(s)")
        return accounts

    except Exception as e:
        logger.error(f"❌ Failed to read accounts: {e}")
        return []

def process_account(line, proxy_manager=None, max_proxy_retries=5):
    """Обработка одного аккаунта с прокси"""
    email_handler = None
    browser = None
    current_proxy = None

    try:
        parts = line.strip().split(':')
        if len(parts) < 2:
            logger.error(f"❌ Invalid format: {line}")
            return False

        email = parts[0].strip()
        password = ':'.join(parts[1:]).strip()

        logger.info(f"{'='*50}")
        logger.info(f"🚀 Processing: {email}")

        # Попытки с разными прокси
        for attempt in range(max_proxy_retries):
            try:
                # Получение прокси
                if proxy_manager and PROXY_CONFIG['enabled']:
                    if attempt == 0:
                        if PROXY_CONFIG['rotation_mode'] == 'round_robin':
                            current_proxy = proxy_manager.get_next_proxy(check=False)
                        else:
                            current_proxy = proxy_manager.get_random_proxy(check=False)
                    else:
                        # На повторных попытках пробуем следующий прокси
                        current_proxy = proxy_manager.get_next_proxy(check=False)

                    if not current_proxy:
                        logger.error("❌ No proxy available")
                        if attempt < max_proxy_retries - 1:
                            proxy_manager.reset_failed_proxies()
                            continue
                        else:
                            log_result(email, "", "", "NO_PROXY_AVAILABLE")
                            return False

                    logger.info(f"🌐 Proxy attempt {attempt + 1}/{max_proxy_retries}: {current_proxy.get('raw', 'N/A')}")
                else:
                    logger.warning("⚠️ Working WITHOUT proxy")

                # Инициализация email handler (только один раз)
                if not email_handler:
                    email_handler = EmailHandler(email, password)
                    if not email_handler.connect():
                        log_result(email, "", "", "IMAP_CONNECTION_FAILED")
                        return False

                # Запуск браузера
                browser = BrowserAutomation(current_proxy)

                # Первая попытка с основным протоколом
                if not browser.start(try_alternative=False):
                    logger.warning(f"⚠️ Browser start failed (attempt {attempt + 1})")

                    # Попытка с альтернативным протоколом (если есть)
                    if current_proxy and current_proxy.get('has_alternative'):
                        logger.info("🔄 Trying alternative proxy protocol (SOCKS5)...")
                        try:
                            browser.close()
                        except:
                            pass

                        browser = BrowserAutomation(current_proxy)
                        if not browser.start(try_alternative=True):
                            logger.warning(f"⚠️ Alternative protocol also failed")

                            if current_proxy and proxy_manager:
                                proxy_manager.mark_proxy_failed(current_proxy)

                            try:
                                browser.close()
                            except:
                                pass

                            if attempt < max_proxy_retries - 1:
                                logger.info(f"🔄 Retrying with next proxy...")
                                continue
                            else:
                                if email_handler:
                                    email_handler.disconnect()
                                log_result(email, "", "", "BROWSER_START_FAILED")
                                return False
                    else:
                        if current_proxy and proxy_manager:
                            proxy_manager.mark_proxy_failed(current_proxy)

                        try:
                            browser.close()
                        except:
                            pass

                        if attempt < max_proxy_retries - 1:
                            logger.info(f"🔄 Retrying with next proxy...")
                            continue
                        else:
                            if email_handler:
                                email_handler.disconnect()
                            log_result(email, "", "", "BROWSER_START_FAILED")
                            return False

                logger.success("✅ Browser started successfully!")

                # Запрос на сброс пароля
                logger.info("📧 Requesting password reset...")
                if not browser.request_password_reset(email):
                    logger.warning(f"⚠️ Password reset request failed")

                    browser.close()

                    if current_proxy and proxy_manager:
                        proxy_manager.mark_proxy_failed(current_proxy)

                    if attempt < max_proxy_retries - 1:
                        logger.info(f"🔄 Retrying with next proxy...")
                        continue
                    else:
                        email_handler.disconnect()
                        log_result(email, "", "", "PASSWORD_RESET_REQUEST_FAILED")
                        return False

                # Прокси работает!
                if current_proxy and proxy_manager:
                    proxy_manager.mark_proxy_working(current_proxy)

                logger.success(f"✅ Proxy is working correctly!")

                # Ожидание письма
                reset_link = email_handler.wait_for_reset_email()
                if not reset_link:
                    browser.close()
                    email_handler.disconnect()
                    log_result(email, "", "", "RESET_EMAIL_NOT_RECEIVED")
                    return False

                # Сброс пароля
                new_password = browser.reset_password(reset_link)
                if not new_password:
                    browser.close()
                    email_handler.disconnect()
                    log_result(email, "", "", "PASSWORD_RESET_FAILED")
                    return False

                # Авторизация
                if not browser.login(email, new_password):
                    browser.close()
                    email_handler.disconnect()
                    log_result(email, new_password, "", "LOGIN_FAILED")
                    return False

                # Извлечение cookies
                cookies = browser.get_cookies()
                cookies_json = save_cookies_json(cookies, email, COOKIES_DIR)
                cookies_netscape = save_cookies_netscape(cookies, email, COOKIES_DIR)

                log_result(email, new_password, cookies_json, "SUCCESS")

                browser.close()
                email_handler.disconnect()

                logger.success(f"✅ Account processed successfully: {email}")
                return True

            except Exception as e:
                logger.error(f"❌ Error on attempt {attempt + 1}: {str(e)[:200]}")

                try:
                    if browser:
                        browser.close()
                except:
                    pass

                if current_proxy and proxy_manager:
                    proxy_manager.mark_proxy_failed(current_proxy)

                if attempt < max_proxy_retries - 1:
                    logger.info(f"🔄 Retrying...")
                    time.sleep(3)
                    continue
                else:
                    try:
                        if email_handler:
                            email_handler.disconnect()
                    except:
                        pass
                    return False

        return False

    except Exception as e:
        logger.error(f"❌ Fatal error: {e}")

        try:
            if browser:
                browser.close()
        except:
            pass

        try:
            if email_handler:
                email_handler.disconnect()
        except:
            pass

        return False

def create_sample_accounts_file():
    """Создание образца файла accounts.txt"""
    accounts_file = BASE_DIR / "accounts.txt"

    sample_content = """# Формат: email:password
# Одна строка = один аккаунт
# Строки начинающиеся с # игнорируются

# Пример:
# your-email@t-online.de:your_password_here

"""

    try:
        with open(accounts_file, 'w', encoding='utf-8') as f:
            f.write(sample_content)
        logger.info(f"✅ Sample accounts.txt created")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to create sample file: {e}")
        return False

def main():
    """Главная функция"""
    logger.info("="*70)
    logger.info("🚀 Kleinanzeigen Account Recovery Tool v2.3")
    logger.info("="*70)
    logger.warning("⚠️  USE ONLY WITH YOUR OWN ACCOUNTS!")
    logger.info("="*70)

    # Инициализация прокси менеджера
    proxy_manager = None
    if PROXY_CONFIG['enabled']:
        logger.info("🌐 Proxy mode: ENABLED")
        proxy_manager = ProxyManager()

        if not proxy_manager.load_proxies():
            logger.error("❌ Failed to load proxies. Please add proxies to proxies.txt")
            logger.info("📝 Example format:")
            logger.info("   170.168.240.14:8080:DETLKQXI6:ohikpcea")
            sys.exit(1)

        logger.info(f"✅ Proxy check before use: {'ENABLED' if PROXY_CONFIG.get('check_before_use') else 'DISABLED (recommended)'}")
    else:
        logger.warning("⚠️ Proxy mode: DISABLED (not recommended!)")

    accounts_file = BASE_DIR / "accounts.txt"

    if not accounts_file.exists():
        logger.error(f"❌ File not found: {accounts_file}")
        logger.info("📝 Creating sample accounts.txt...")

        if create_sample_accounts_file():
            logger.info("✅ Sample file created. Add your accounts and run again.")
        else:
            logger.error("❌ Failed to create sample file")

        sys.exit(1)

    accounts = read_accounts_file(accounts_file)

    if not accounts:
        logger.error("❌ No valid accounts found")
        logger.info("📝 Format: email:password (one per line)")
        sys.exit(1)

    logger.info(f"📊 Found {len(accounts)} account(s) to process")

    try:
        logger.warning("\n⚠️  IMPORTANT: This will reset passwords for all accounts!")
        response = input("Continue? (yes/no): ").strip().lower()

        if response not in ['yes', 'y', 'да']:
            logger.info("Operation cancelled")
            sys.exit(0)
    except KeyboardInterrupt:
        logger.info("\nOperation cancelled")
        sys.exit(0)

    success_count = 0
    failed_accounts = []

    for idx, account in enumerate(accounts, 1):
        logger.info(f"\n{'='*70}")
        logger.info(f"🔄 Processing account {idx}/{len(accounts)}")
        logger.info(f"{'='*70}")

        if process_account(account, proxy_manager, max_proxy_retries=PROXY_CONFIG['max_retries']):
            success_count += 1
        else:
            failed_accounts.append(account.split(':')[0])

        if idx < len(accounts):
            logger.info("⏸️  Waiting 5 seconds before next account...")
            time.sleep(5)

    logger.info("\n" + "="*70)
    logger.info("📊 FINAL STATISTICS:")
    logger.info("="*70)
    logger.info(f"   Total accounts: {len(accounts)}")
    logger.info(f"   ✅ Successful: {success_count}")
    logger.info(f"   ❌ Failed: {len(accounts) - success_count}")

    if failed_accounts:
        logger.info("\n❌ Failed accounts:")
        for email in failed_accounts:
            logger.info(f"   - {email}")

    if proxy_manager:
        stats = proxy_manager.get_statistics()
        logger.info(f"\n🌐 Proxy statistics:")
        logger.info(f"   Total proxies: {stats['total_proxies']}")
        logger.info(f"   Working proxies: {stats['working_proxies']}")
        logger.info(f"   Failed proxies: {stats['failed_proxies']}")

        if stats['usage_count']:
            logger.info(f"\n📊 Proxy usage:")
            for proxy, count in stats['usage_count'].items():
                logger.info(f"   {proxy}: {count} time(s)")

    logger.info("="*70)
    logger.info(f"📁 Results: {RESULTS_DIR}")
    logger.info(f"🍪 Cookies: {COOKIES_DIR}")
    logger.info("="*70)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.warning("\n⚠️  Program interrupted")
        sys.exit(0)
    except Exception as e:
        logger.error(f"❌ Fatal error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)