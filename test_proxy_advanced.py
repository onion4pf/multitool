import requests
import socket
import sys
from loguru import logger
from urllib.parse import urlparse

def test_direct_connection(host, port):
    """Прямой тест TCP соединения"""
    logger.info(f"🔌 Testing direct TCP connection to {host}:{port}")
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(10)
        result = sock.connect_ex((host, int(port)))
        sock.close()

        if result == 0:
            logger.success(f"✅ TCP connection successful!")
            return True
        else:
            logger.error(f"❌ TCP connection failed (error code: {result})")
            return False
    except Exception as e:
        logger.error(f"❌ TCP test failed: {e}")
        return False

def test_proxy_authentication(proxy_url, username=None, password=None):
    """Тест авторизации на прокси"""
    logger.info(f"🔐 Testing proxy authentication...")

    if username and password:
        proxy_with_auth = proxy_url.replace('://', f'://{username}:{password}@')
    else:
        proxy_with_auth = proxy_url

    proxies = {
        "http": proxy_with_auth,
        "https": proxy_with_auth
    }

    test_urls = [
        "http://httpbin.org/ip",
        "http://ip-api.com/json",
        "http://ifconfig.me/ip",
    ]

    for test_url in test_urls:
        try:
            logger.info(f"📡 Testing with {test_url}")
            response = requests.get(
                test_url,
                proxies=proxies,
                timeout=30,
                headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0'
                }
            )

            if response.status_code == 200:
                logger.success(f"✅ Proxy works! Response: {response.text[:200]}")
                return True
            else:
                logger.warning(f"⚠️ Status code: {response.status_code}")
        except requests.exceptions.ProxyError as e:
            logger.error(f"❌ Proxy authentication error: {e}")
        except requests.exceptions.Timeout:
            logger.error(f"❌ Timeout on {test_url}")
        except Exception as e:
            logger.error(f"❌ Error: {e}")

    return False

def test_https_support(proxy_url, username=None, password=None):
    """Тест поддержки HTTPS"""
    logger.info(f"🔒 Testing HTTPS support...")

    if username and password:
        proxy_with_auth = proxy_url.replace('://', f'://{username}:{password}@')
    else:
        proxy_with_auth = proxy_url

    proxies = {
        "http": proxy_with_auth,
        "https": proxy_with_auth
    }

    try:
        response = requests.get(
            "https://httpbin.org/ip",
            proxies=proxies,
            timeout=30,
            verify=False  # Игнорируем SSL ошибки
        )

        if response.status_code == 200:
            logger.success(f"✅ HTTPS works! IP: {response.text}")
            return True
        else:
            logger.warning(f"⚠️ HTTPS returned: {response.status_code}")
    except Exception as e:
        logger.error(f"❌ HTTPS test failed: {e}")

    return False

def test_kleinanzeigen_access(proxy_url, username=None, password=None):
    """Тест доступа к kleinanzeigen.de"""
    logger.info(f"🌐 Testing access to kleinanzeigen.de...")

    if username and password:
        proxy_with_auth = proxy_url.replace('://', f'://{username}:{password}@')
    else:
        proxy_with_auth = proxy_url

    proxies = {
        "http": proxy_with_auth,
        "https": proxy_with_auth
    }

    try:
        response = requests.get(
            "https://www.kleinanzeigen.de",
            proxies=proxies,
            timeout=30,
            verify=False,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0'
            }
        )

        if response.status_code == 200:
            logger.success(f"✅ kleinanzeigen.de accessible!")
            return True
        else:
            logger.warning(f"⚠️ Status: {response.status_code}")
    except Exception as e:
        logger.error(f"❌ kleinanzeigen.de test failed: {e}")

    return False

def parse_proxy(proxy_string):
    """
    Универсальный парсер прокси
    Поддерживаемые форматы:
    - host:port:username:password
    - host:port@username:password
    - http://username:password@host:port
    - socks5://username:password@host:port
    - username:password@host:port
    """
    try:
        proxy_string = proxy_string.strip()

        # Формат: protocol://username:password@host:port
        if '://' in proxy_string:
            parsed = urlparse(proxy_string)
            return {
                'host': parsed.hostname,
                'port': parsed.port,
                'username': parsed.username,
                'password': parsed.password,
                'protocol': parsed.scheme
            }

        # Формат: host:port:username:password
        elif proxy_string.count(':') == 3:
            parts = proxy_string.split(':')
            return {
                'host': parts[0],
                'port': parts[1],
                'username': parts[2],
                'password': parts[3],
                'protocol': 'http'
            }

        # Формат: host:port@username:password
        elif '@' in proxy_string and proxy_string.count(':') == 2:
            server_part, auth_part = proxy_string.split('@')
            host, port = server_part.split(':')
            username, password = auth_part.split(':')
            return {
                'host': host,
                'port': port,
                'username': username,
                'password': password,
                'protocol': 'http'
            }

        # Формат: username:password@host:port
        elif '@' in proxy_string:
            auth_part, server_part = proxy_string.split('@')
            username, password = auth_part.split(':')
            host, port = server_part.split(':')
            return {
                'host': host,
                'port': port,
                'username': username,
                'password': password,
                'protocol': 'http'
            }

        # Формат: host:port (без авторизации)
        elif proxy_string.count(':') == 1:
            host, port = proxy_string.split(':')
            return {
                'host': host,
                'port': port,
                'username': None,
                'password': None,
                'protocol': 'http'
            }

        else:
            return None

    except Exception as e:
        logger.error(f"❌ Parse error: {e}")
        return None

def full_proxy_test(proxy_string):
    """Полный тест прокси"""
    logger.info("="*70)
    logger.info("🧪 COMPREHENSIVE PROXY TEST")
    logger.info("="*70)

    # Парсинг прокси
    proxy_data = parse_proxy(proxy_string)

    if not proxy_data:
        logger.error("❌ Invalid proxy format!")
        logger.info("\n📝 Supported formats:")
        logger.info("   1. host:port:username:password")
        logger.info("   2. host:port@username:password")
        logger.info("   3. username:password@host:port")
        logger.info("   4. http://username:password@host:port")
        logger.info("   5. socks5://username:password@host:port")
        logger.info("   6. host:port (no auth)")
        logger.info(f"\n❌ You entered: {proxy_string}")
        return False

    host = proxy_data['host']
    port = proxy_data['port']
    username = proxy_data['username']
    password = proxy_data['password']
    protocol = proxy_data['protocol']

    proxy_url = f"{protocol}://{host}:{port}"

    logger.info(f"📝 Proxy server: {host}:{port}")
    logger.info(f"🔌 Protocol: {protocol}")
    logger.info(f"👤 Username: {username if username else 'None'}")
    logger.info(f"🔑 Password: {'***' if password else 'None'}")
    logger.info("="*70)

    results = {}

    # Тест 1: TCP соединение
    logger.info("\n🔍 TEST 1: Direct TCP Connection")
    logger.info("-" * 70)
    results['tcp'] = test_direct_connection(host, port)

    # Тест 2: Авторизация
    logger.info("\n🔍 TEST 2: Proxy Authentication (HTTP)")
    logger.info("-" * 70)
    results['auth'] = test_proxy_authentication(proxy_url, username, password)

    # Тест 3: HTTPS
    logger.info("\n🔍 TEST 3: HTTPS Support")
    logger.info("-" * 70)
    results['https'] = test_https_support(proxy_url, username, password)

    # Тест 4: Доступ к kleinanzeigen.de
    logger.info("\n🔍 TEST 4: kleinanzeigen.de Access")
    logger.info("-" * 70)
    results['kleinanzeigen'] = test_kleinanzeigen_access(proxy_url, username, password)

    # Результаты
    logger.info("\n" + "="*70)
    logger.info("📊 TEST RESULTS:")
    logger.info("="*70)
    logger.info(f"✔️  TCP Connection:     {'✅ PASS' if results['tcp'] else '❌ FAIL'}")
    logger.info(f"✔️  HTTP Auth:          {'✅ PASS' if results['auth'] else '❌ FAIL'}")
    logger.info(f"✔️  HTTPS Support:      {'✅ PASS' if results['https'] else '❌ FAIL'}")
    logger.info(f"✔️  kleinanzeigen.de:   {'✅ PASS' if results['kleinanzeigen'] else '❌ FAIL'}")
    logger.info("="*70)

    # Детальная диагностика
    logger.info("\n📋 DETAILED DIAGNOSIS:")
    logger.info("="*70)

    if all(results.values()):
        logger.success("✅✅✅ PROXY IS FULLY WORKING! ✅✅✅")
        logger.info("\n💡 Next steps:")
        logger.info("   1. Use this proxy in proxies.txt")
        logger.info("   2. Enable proxy in config.py: PROXY_CONFIG['enabled'] = True")
        logger.info("   3. Run: python main.py")
        return True

    elif results['tcp'] and not results['auth']:
        logger.error("❌ DIAGNOSIS: Proxy rejects authentication")
        logger.info("\n🔍 Possible reasons:")
        logger.info("   1. Wrong username or password")
        logger.info("   2. Account expired or suspended")
        logger.info("   3. IP whitelist not configured")
        logger.info("\n💡 Solutions:")
        logger.info("   1. Check credentials in your proxy provider account")
        logger.info("   2. Verify account is active and has balance")
        logger.info("   3. Add your current IP to whitelist")
        return False

    elif results['tcp'] and results['auth'] and not results['https']:
        logger.error("❌ DIAGNOSIS: Proxy doesn't support HTTPS")
        logger.info("\n🔍 This is an HTTP-only proxy")
        logger.info("💡 kleinanzeigen.de requires HTTPS support")
        logger.info("💡 You need a proxy with HTTPS/CONNECT support")
        return False

    elif not results['tcp']:
        logger.error("❌ DIAGNOSIS: Cannot connect to proxy server")
        logger.info("\n🔍 Possible reasons:")
        logger.info("   1. Proxy is blocked by your ISP/firewall")
        logger.info("   2. Proxy is down or dead")
        logger.info("   3. Wrong host or port")
        logger.info("   4. Proxy blocked in Russia")
        logger.info("\n💡 Solutions:")
        logger.info("   1. Enable VPN on your computer")
        logger.info("   2. Try different proxy provider")
        logger.info("   3. Use Russian residential proxies")
        logger.info("   4. Run from VPS outside Russia")
        return False

    else:
        logger.warning("⚠️ DIAGNOSIS: Partial connectivity")
        logger.info("\n🔍 Proxy works but has issues")
        logger.info("💡 May be unstable or overloaded")
        logger.info("💡 Try different proxy from same provider")
        return False

if __name__ == "__main__":
    import warnings
    warnings.filterwarnings('ignore')

    print("\n" + "="*70)
    print("🧪 PROXY TESTING TOOL")
    print("="*70)

    if len(sys.argv) > 1:
        proxy = sys.argv[1]
    else:
        print("\n📝 Supported proxy formats:")
        print("   1. 170.168.240.14:8080:DETLKQXI6:ohikpcea")
        print("   2. 170.168.240.14:8080@DETLKQXI6:ohikpcea")
        print("   3. DETLKQXI6:ohikpcea@170.168.240.14:8080")
        print("   4. http://DETLKQXI6:ohikpcea@170.168.240.14:8080")
        print("   5. socks5://DETLKQXI6:ohikpcea@170.168.240.14:8080")
        print("   6. 170.168.240.14:8080 (no auth)")

        proxy = input("\n👉 Enter proxy: ").strip()

    if not proxy:
        logger.error("❌ No proxy specified")
        sys.exit(1)

    success = full_proxy_test(proxy)

    print("\n" + "="*70)
    if success:
        print("✅ RESULT: Proxy is READY to use!")
    else:
        print("❌ RESULT: Proxy is NOT suitable")
    print("="*70 + "\n")

    sys.exit(0 if success else 1)