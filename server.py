import sqlite3
import random
import smtplib
import json
import base64
import hashlib
import shutil
import os
import csv
import io
import re
import openpyxl
import requests
import time
import threading
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from functools import wraps
from flask import Flask, request, jsonify, send_from_directory, session, redirect, render_template_string, url_for
from flask import Response, render_template
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_login import current_user
from dotenv import load_dotenv
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from jinja2 import Undefined

load_dotenv()

app = Flask(__name__)

# Учим Flask доверять заголовкам прокси-серверов (Cloudflare, Nginx)
# Цифра 1 означает, что мы доверяем одному слою прокси перед нами
app.wsgi_app = ProxyFix(
    app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1
)

# === НАСТРОЙКИ БЕЗОПАСНОСТИ FLASK ===

# 1. Ограничение размера загружаемого файла (например, 10 Мегабайт)
# Защитит сервер от зависания при загрузке огромных файлов
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024

# 2. Безопасность сессионных Cookie
app.config['SESSION_COOKIE_NAME'] = 'rb_session'
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)

# Инициализация защиты от спама (Limiter)
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["500 per day", "100 per hour"], # Базовый лимит для всех страниц (чтобы не парсили сайт)
    storage_uri="memory://" # Храним счетчики в оперативной памяти
)

# Добавляем глобальный словарь для кэша в оперативной памяти
CATALOG_CACHE = {"data": None, "updated_at": 0}
CACHE_TTL = 30 # Время жизни кэша в секундах

# ЗАГОЛОВКИ БЕЗОПАСНОСТИ
@app.after_request
def add_security_headers(response):
    # Защита от Clickjacking
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    # Запрет браузеру угадывать типы файлов
    response.headers['X-Content-Type-Options'] = 'nosniff'
    # Базовая защита от XSS
    response.headers['X-XSS-Protection'] = '1; mode=block'
    # Строгая политика Referrer
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'

    # HSTS (принудительное использование HTTPS на 1 год, включая поддомены)
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains; preload'

    # Content-Security-Policy (CSP) — разрешаем скрипты, стили и API с самого сайта, а также GTM, LiqPay и сокеты
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://www.googletagmanager.com https://tagmanager.google.com https://www.google-analytics.com https://static.liqpay.ua https://cdnjs.cloudflare.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://www.googletagmanager.com https://tagmanager.google.com https://cdnjs.cloudflare.com; "
        "img-src 'self' data: https: https://www.googletagmanager.com https://ssl.gstatic.com https://www.gstatic.com https://*.google-analytics.com; "
        "connect-src 'self' https://cdnjs.cloudflare.com https://api.novaposhta.ua https://api.keepincrm.com https://www.google-analytics.com https://region1.google-analytics.com https://*.google-analytics.com https://*.analytics.google.com https://www.googletagmanager.com https://*.google.com https://*.g.doubleclick.net https://pagead2.googlesyndication.com ws: wss:; "
        "frame-src 'self' https://www.googletagmanager.com https://static.liqpay.ua https://www.liqpay.ua https://liqpay.ua; "
        "font-src 'self' https://fonts.gstatic.com data:;"
    )

    # Запрещаем кэширование API, админки и HTML-страниц
    if request.path.startswith('/api/') or request.path.startswith('/admin') or request.path.startswith(
            '/superadmin') or response.mimetype == 'text/html' or response.status_code in (301, 302):
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0, private'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        response.headers['Vary'] = 'Cookie'

    # Гасим хвост старой cookie 'session', если браузер всё ещё её присылает
    if 'session' in request.cookies:
        response.delete_cookie('session', path='/')

    return response

# === СЛОВАРЬ ДЛЯ ИСПРАВЛЕНИЯ РАСКЛАДКИ (QWERTY -> ЙЦУКЕН) ===
ENG_TO_RUS_MAP = {
    "q":"й", "w":"ц", "e":"у", "r":"к", "t":"е", "y":"н", "u":"г", "i":"ш", "o":"щ", "p":"з", "[":"х", "]":"ъ",
    "a":"ф", "s":"ы", "d":"в", "f":"а", "g":"п", "h":"р", "j":"о", "k":"л", "l":"д", ";":"ж", "'":"э",
    "z":"я", "x":"ч", "c":"с", "v":"м", "b":"и", "n":"т", "m":"ь", ",":"б", ".":"ю", "/":".", "`": "ё",
    "Q":"Й", "W":"Ц", "E":"У", "R":"К", "T":"Е", "Y":"Н", "U":"Г", "I":"Ш", "O":"Щ", "P":"З", "{":"Х", "}":"Ъ",
    "A":"Ф", "S":"Ы", "D":"В", "F":"А", "G":"П", "H":"Р", "J":"О", "K":"Л", "L":"Д", ":":"Ж", '"':"Э",
    "Z":"Я", "X":"Ч", "C":"С", "V":"М", "B":"И", "N":"Т", "M":"Ь", "<":"Б", ">":"Ю", "?":",", "~":"Ё",
    "@": "\"" # Иногда бывает полезно
}

# Словарь для расшифровки кодов оплаты
PAYMENT_MAP = {
    'cod': 'Наложенный платеж (Післяплата)',
    'card_online': 'Картой на сайте (LiqPay/WayForPay)',
    'seller_privat': 'На карту ФОП/Приват',
    'seller_cashless': 'Безналичный расчет (Счет)'
}

# Словарь для расшифровки доставки
DELIVERY_MAP = {
    'np': 'Новая Почта',
    'up': 'Укрпочта Стандарт',
    'upe': 'Укрпочта Экспресс',
    'meest': 'Meest Почта',
    'self': 'Самовывоз'
}


# Новый маппинг этапов заказа согласно списку CRM
CRM_STAGE_MAP = {
    1: {"ru": "Необработанные", "ua": "Необроблені"},
    2: {"ru": "Принятие решения", "ua": "Прийняття рішення"},
    3: {"ru": "Первый контакт", "ua": "Перший контакт"},
    4: {"ru": "Переговоры", "ua": "Переговори"},
    5: {"ru": "Договор", "ua": "Договір"},
    6: {"ru": "Выполнение", "ua": "Виконання"},
    8: {"ru": "Оплачено", "ua": "Оплачено"},
    7: {"ru": "Отменен", "ua": "Скасовано"},
    99: {"ru": "Планируется повторный звонок", "ua": "Планується повторний дзвінок"}
}

def fix_layout(text):
    """Меняет английские буквы на русские/украинские по раскладке"""
    return "".join([ENG_TO_RUS_MAP.get(char, char) for char in text])

# ==================================================
# НАСТРОЙКИ ПОЧТЫ И СЕКРЕТЫ
# ==================================================
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
EMAIL_SENDER = os.getenv("EMAIL_SENDER", "")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD", "")
# ==================================================

DB_NAME = "radiobox.db"
# Берем ключ из .env, а если его там нет — генерируем случайный (для безопасности)
app.secret_key = os.getenv("SECRET_KEY", os.urandom(24))

def cleanup_deleted_products():
    """Удаляет товары из корзины старше 30 дней"""
    try:
        with sqlite3.connect(DB_NAME) as conn:
            month_ago = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute("DELETE FROM products WHERE deleted_at IS NOT NULL AND deleted_at < ?", (month_ago,))
            conn.commit()
    except: pass

def cleanup_old_chats():
    """Автоматически удаляет тикеты чата и их сообщения старше 60 дней"""
    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            cutoff = (datetime.now() - timedelta(days=60)).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute("DELETE FROM chat_messages WHERE ticket_id IN (SELECT id FROM chat_tickets WHERE updated_at < ?)", (cutoff,))
            conn.execute("DELETE FROM chat_tickets WHERE updated_at < ?", (cutoff,))
            conn.commit()
    except:
        pass

def init_db():
    make_daily_backup()

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()

        cursor.execute('''
                    CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        surname TEXT NOT NULL,
                        email TEXT UNIQUE NOT NULL,
                        phone TEXT,
                        password TEXT NOT NULL,
                        role TEXT DEFAULT 'client',  -- 'client', 'manager', 'superadmin'
                        sound_enabled INTEGER DEFAULT 1
                    )
                ''')

        # Создаем таблицу КАТЕГОРИЙ (если её нет)
        cursor.execute('''
                    CREATE TABLE IF NOT EXISTS categories (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        slug TEXT UNIQUE,
                        parent_slug TEXT,
                        title_ru TEXT,
                        title_ua TEXT,
                        position INTEGER DEFAULT 0
                    )
                ''')

        # 2. Заказы
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_name TEXT, user_surname TEXT, user_phone TEXT, user_email TEXT,
                delivery_method TEXT, delivery_address TEXT,
                payment_method TEXT, payment_status TEXT DEFAULT 'unpaid', 
                comment TEXT, total_price REAL, status TEXT DEFAULT 'Новый',
                items_json TEXT, created_at TEXT, ttn TEXT
            )
        ''')

        # 4. Товары
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sku TEXT, title_ru TEXT, title_ua TEXT, price REAL,
                in_stock INTEGER DEFAULT 1, qty_stock INTEGER DEFAULT 0,
                category TEXT, subcategory TEXT, images_json TEXT,
                on_index INTEGER DEFAULT 0, is_visible INTEGER DEFAULT 1,
                created_at TEXT
            )
        ''')

        # 5. ОТЗЫВЫ (Вернул на место)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER, 
                author TEXT,
                rating INTEGER,
                comment TEXT,
                date TEXT,
                reply TEXT, 
                is_visible INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # 6. БАННЕРЫ (Добавляем новую таблицу)
        cursor.execute('''
                    CREATE TABLE IF NOT EXISTS banners (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        filename TEXT NOT NULL,
                        file_type TEXT DEFAULT 'image', -- 'image' или 'video'
                        position INTEGER DEFAULT 0,
                        is_visible INTEGER DEFAULT 1,
                        created_at TEXT
                    )
                ''')

        # 7. НАСТРОЙКИ (Ключ-Значение)
        cursor.execute('''
                    CREATE TABLE IF NOT EXISTS settings (
                        key TEXT PRIMARY KEY,
                        value TEXT
                    )
                ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS order_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER,
                message_ru TEXT,
                message_ua TEXT,
                created_at TEXT
            )
        ''')

        # 10. Сопутствующие товары (связь многие-ко-многим)
        cursor.execute('''
                            CREATE TABLE IF NOT EXISTS product_related (
                                product_id INTEGER NOT NULL,
                                related_id INTEGER NOT NULL,
                                PRIMARY KEY (product_id, related_id),
                                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
                                FOREIGN KEY (related_id) REFERENCES products(id) ON DELETE CASCADE
                            )
                        ''')

        # 11. ЧАТ ПОДДЕРЖКИ: ТИКЕТЫ И СООБЩЕНИЯ
        cursor.execute('''
                            CREATE TABLE IF NOT EXISTS chat_tickets (
                                id INTEGER PRIMARY KEY AUTOINCREMENT,
                                visitor_token TEXT NOT NULL,
                                user_id INTEGER,
                                user_name TEXT DEFAULT '',
                                lang TEXT DEFAULT 'ru',
                                subject TEXT DEFAULT '',
                                status TEXT DEFAULT 'open',
                                ai_paused INTEGER DEFAULT 0,
                                unread_user INTEGER DEFAULT 0,
                                unread_admin INTEGER DEFAULT 0,
                                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                            )
                        ''')

        cursor.execute('''
                            CREATE TABLE IF NOT EXISTS chat_messages (
                                id INTEGER PRIMARY KEY AUTOINCREMENT,
                                ticket_id INTEGER NOT NULL,
                                sender TEXT NOT NULL, -- 'user', 'ai', 'admin'
                                text TEXT NOT NULL,
                                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                                FOREIGN KEY (ticket_id) REFERENCES chat_tickets(id) ON DELETE CASCADE
                            )
                        ''')

        # Заполним дефолтными, если пусто
        default_settings = {
            'site_url': 'https://radio-box.com.ua',
            'gtm_id': 'GTM-NLXR4MGP',
            'ga4_id': 'G-N62XN9JLT7',
            'google_verification': '',
            'robots_txt': 'User-agent: *\nDisallow: /admin\nDisallow: /superadmin\nDisallow: /cart\nDisallow: /api\nDisallow: *?search=\nAllow: /',
            'crm_api_key': '',
            'gemini_api_key': '',
            'nova_poshta_api_key': 'ВАШ_ТЕКУЩИЙ_КЛЮЧ_ИЗ_КОДА',  # Перенесите сюда ключ из кода
            'privatbank_merchant_id': '',
            'privatbank_password': '',
            'iban_details': 'UA000000000000000000000000000',
            'mfo_details': '300001',
            'edrpou_details': '12345678',
            'beneficiary_details': 'ФОП Олещенко Микита',

            # --- НОВЫЕ ПОЛЯ ДЛЯ ФИДА ---
            'feed_sku_from': '',
            'feed_sku_to': '',
            'feed_in_stock_only': '0'
            }

        for k, v in default_settings.items():
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

        # === ВАЖНЫЕ МИГРАЦИИ ===
        # Этот блок спасет твою админку. Он добавляет колонки в старую таблицу orders.
        columns_to_add = [
            ("orders", "ttn", "TEXT DEFAULT ''"),
            ("orders", "comment", "TEXT DEFAULT ''"),
            ("orders", "delivery_address", "TEXT DEFAULT ''"),
            ("orders", "delivery_method", "TEXT DEFAULT ''"),
            ("orders", "payment_method", "TEXT DEFAULT ''"),
            ("orders", "payment_status", "TEXT DEFAULT 'unpaid'"),
            ("orders", "crm_id", "INTEGER DEFAULT 1"),
            ("orders", "status_ua", "TEXT DEFAULT ''")
        ]

        # === МИГРАЦИЯ ДЛЯ ТОВАРОВ (добавляем новые поля) ===
        product_cols = [
            ("products", "description_ru", "TEXT DEFAULT ''"),
            ("products", "description_ua", "TEXT DEFAULT ''"),
            ("products", "position", "INTEGER DEFAULT 0"),
            ("products", "deleted_at", "TEXT"),
            ("products", "created_at", "TEXT DEFAULT CURRENT_TIMESTAMP"),
            ("products", "on_index", "INTEGER DEFAULT 0"),
            ("products", "seo_title", "TEXT DEFAULT ''"),
            ("products", "seo_description", "TEXT DEFAULT ''")
        ]

        new_columns = [
            ("products", "position", "INTEGER DEFAULT 0"),
            ("products", "subcategory", "TEXT DEFAULT ''"),
            ("products", "seo_title", "TEXT DEFAULT ''"),
            ("products", "seo_description", "TEXT DEFAULT ''"),
            ("products", "seo_title_ua", "TEXT DEFAULT ''"),
            ("products", "seo_description_ua", "TEXT DEFAULT ''"),
            ("products", "unit_type", "TEXT DEFAULT 'pcs'"),
            ("products", "on_index", "INTEGER DEFAULT 0"),
            ("products", "is_visible", "INTEGER DEFAULT 1"),
            ("products", "deleted_at", "TEXT"),
            ("products", "quantity", "INTEGER DEFAULT 0"),
            # Добавьте сюда другие, если вдруг чего-то не хватает
        ]

        # === МИГРАЦИЯ ДЛЯ КАТЕГОРИЙ (SEO) ===
        category_cols = [
            ("categories", "seo_title_ru", "TEXT DEFAULT ''"),
            ("categories", "seo_description_ru", "TEXT DEFAULT ''"),
            ("categories", "seo_title_ua", "TEXT DEFAULT ''"),
            ("categories", "seo_description_ua", "TEXT DEFAULT ''")
        ]

        # === МИГРАЦИЯ ДЛЯ ПОЛЬЗОВАТЕЛЕЙ ===
        user_cols = [
            ("users", "sound_enabled", "INTEGER DEFAULT 1"),
            ("users", "token_version", "INTEGER DEFAULT 1"),
        ]

        for table, col, dtype in category_cols + user_cols:
            try:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {dtype}")
                print(f"[Migration] Добавлена колонка {col} в таблицу {table}")
            except sqlite3.OperationalError:
                pass

        for table, col, dtype in new_columns:
            try:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {dtype}")
            except:
                pass

        for table, col, dtype in product_cols:
            try:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {dtype}")
            except sqlite3.OperationalError:
                # Ошибка возникает, если колонка уже есть. Это нормально, просто пропускаем.
                pass

            # === ДОБАВИТЬ ВОТ ЭТО (ЛЕЧЕНИЕ NULL) ===
        try:
            cursor.execute("UPDATE products SET on_index = 0 WHERE on_index IS NULL")
            conn.commit()
        except:
            pass

        cleanup_deleted_products()  # Запуск очистки при старте

        # --- Вставь это в init_db() или в начало запуска ---
        # Проверяем, есть ли колонка css_style в таблице banners
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("ALTER TABLE banners ADD COLUMN css_style TEXT DEFAULT ''")
                print("✅ Added css_style column to banners")
            except sqlite3.OperationalError:
                pass  # Колонка уже есть

            try:
                cursor.execute("ALTER TABLE banners ADD COLUMN target_lang TEXT DEFAULT 'all'")
                print("✅ Added target_lang column to banners")
            except sqlite3.OperationalError:
                pass  # Колонка уже есть

        # Добавление колонки brand в таблицу products
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("ALTER TABLE products ADD COLUMN brand TEXT DEFAULT NULL")
                print("✅ Колонка 'brand' успешно добавлена в таблицу 'products'")
            except sqlite3.OperationalError:
                pass  # Колонка уже есть

        for table, col, dtype in columns_to_add:
            try:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {dtype}")
                print(f"[Migration] Добавлена колонка {col} в таблицу {table}")
            except sqlite3.OperationalError:
                pass # Колонка уже есть, идем дальше

        # === МАССОВОЕ ОБНОВЛЕНИЕ СТАТУСОВ ===
        # Если заказ оплачен, но статус не "Оплаченный" — исправляем
        try:
            cursor.execute(
                "UPDATE orders SET status = 'Оплаченный' WHERE payment_status = 'paid' AND status != 'Оплаченный'")
            print("[Init] Статусы оплаченных заказов обновлены.")
        except:
            pass

            # 4. ЛЕЧЕНИЕ ПОРЯДКА: Если у товаров position везде 0, сортировка глючит.
            # Проставим им position равный их ID, чтобы был хоть какой-то стартовый порядок.
            cursor.execute("SELECT count(*) FROM products WHERE position != 0")
            has_positions = cursor.fetchone()[0]

            if has_positions == 0:
                print("🔧 Исправляем пустые позиции товаров...")
                cursor.execute("UPDATE products SET position = id")
                conn.commit()

        cleanup_deleted_products()  # Запуск очистки при старте
        cleanup_old_chats() # Удаление тикетов чата старше 60 дней
        conn.commit()


# === БЭКАПЫ ===
def make_daily_backup():
    if not os.path.exists('backups'):
        os.makedirs('backups')

    date_str = datetime.now().strftime("%Y-%m-%d")
    backup_name = f"backups/radiobox_{date_str}.db"

    # Делаем бэкап, если его еще нет за сегодня
    if not os.path.exists(backup_name) and os.path.exists(DB_NAME):
        shutil.copy(DB_NAME, backup_name)
        print(f"[Backup] Создана копия: {backup_name}")

    # Удаление старых бэкапов (оставляем 5 последних)
    files = sorted(os.listdir('backups'))
    if len(files) > 5:
        for f in files[:-5]:
            os.remove(os.path.join('backups', f))
            print(f"[Backup] Удален старый файл: {f}")

def _is_session_token_valid():
    user_id = session.get('user_id')
    if not user_id:
        return False
    tv = session.get('tv')
    try:
        with sqlite3.connect(DB_NAME) as conn:
            row = conn.execute("SELECT token_version, role FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return False
        db_tv = int(row[0] if row[0] is not None else 1)
        if tv is None or int(tv) != db_tv:
            return False
        session['role'] = row[1]
        return True
    except Exception:
        return False

# === ДЕКОРАТОР ДЛЯ ЗАЩИТЫ АДМИНКИ ===
def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not _is_session_token_valid():
                session.clear()
                if request.path.startswith('/superadmin'):
                    return redirect('/superadmin/login')
                if request.path.startswith('/admin'):
                    return redirect('/admin/ru/login')
                return jsonify({"success": False, "error": "Нужна авторизация"}), 401

            user_role = session.get('role')

            # Супер-админ проходит везде, остальные — по списку ролей
            if user_role == 'superadmin' or user_role in allowed_roles:
                return f(*args, **kwargs)

            return "Доступ запрещен: недостаточно прав", 403

        return decorated_function

    return decorator

# === ФУНКЦИЯ ОТПРАВКИ ПИСЬМА ===
def send_email_real(to_email, subject, body):
    try:
        msg = MIMEText(body)
        msg['Subject'] = subject
        msg['From'] = EMAIL_SENDER
        msg['To'] = to_email

        print(f"[*] Подключение к Gmail для отправки на {to_email}...")

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(EMAIL_SENDER, EMAIL_PASSWORD)
            server.sendmail(EMAIL_SENDER, to_email, msg.as_string())

        print("[+] Письмо успешно отправлено!")
        return True
    except Exception as e:
        print(f"[-] Ошибка отправки Email: {e}")
        return False


# === РОУТЫ ===

@app.route('/')
def index():
    return redirect('/ua/', code=301)

@app.route('/ru')
@app.route('/ru/')
def redirect_ru():
    return serve_static('ru/index.html')

@app.route('/ua')
@app.route('/ua/')
def redirect_ua():
    return serve_static('ua/index.html')

@app.route('/ru/index.html')
def redirect_ru_index():
    return redirect('/ru/', code=301)

@app.route('/ua/index.html')
def redirect_ua_index():
    return redirect('/ua/', code=301)

@app.route('/index.html')
def redirect_root_index():
    return redirect('/ua/', code=301)

class SafeObject:
    def __getattr__(self, name):
        return ""
    def __getitem__(self, key):
        return ""

@app.route('/<path:path>')
@limiter.exempt
def serve_static(path):
    if path.endswith('.html'):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                html_content = f.read()

            gtm_id = get_setting('gtm_id') or ''
            purchase_data = session.pop('purchase_data', None)

            # --- НОВЫЙ БЛОК ДЛЯ OPEN GRAPH ---
            product_data = SafeObject()
            if 'product.html' in path:
                product_id = request.args.get('id')
                if product_id:
                    with sqlite3.connect(DB_NAME) as conn:
                        conn.row_factory = sqlite3.Row
                        cursor = conn.cursor()
                        cursor.execute("SELECT * FROM products WHERE id=?", (product_id,))
                        row = cursor.fetchone()
                        if row:
                            p_dict = dict(row)
                            # Достаем главную картинку из JSON
                            try:
                                images = json.loads(p_dict['images_json'])
                                p_dict['image'] = images[0] if images else ''
                            except:
                                p_dict['image'] = ''
                            product_data = p_dict
            # --- КОНЕЦ НОВОГО БЛОКА ---

            is_ua = path.startswith('ua/') or '/ua/' in request.path

            return render_template_string(
                html_content,
                gtm_id=gtm_id,
                purchase_data=purchase_data,
                product=product_data,  # Передаем реальный товар для SEO!
                category=SafeObject(),
                request=request,  # Передаем request, чтобы получить полный URL сайта
                is_ua=is_ua
            )
        except FileNotFoundError:
            return "Not found", 404

    return send_from_directory('.', path)

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    hashed_pw = generate_password_hash(data['password'])
    role = 'client'  # По умолчанию все новые - клиенты

    try:
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO users (name, surname, email, phone, password, role)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (data['name'], data['surname'], data['email'], data['phone'], hashed_pw, role))
            conn.commit()
            user_id = cursor.lastrowid

            # Сразу записываем в сессию
            session['user_id'] = user_id
            session['email'] = data['email']
            session['role'] = role
            session['tv'] = 1

            return jsonify({
                "success": True,
                "user": {
                    "id": user_id,
                    "name": data['name'],
                    "surname": data['surname'],
                    "phone": data['phone'],
                    "email": data['email'],
                    "role": role
                }
            })
    except sqlite3.IntegrityError:
        return jsonify({"success": False, "error": "Пользователь с таким Email уже существует!"})


@app.route('/api/login', methods=['POST'])
@limiter.limit("3 per minute")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip()
    password = data.get('password') or ''
    if not email or not password:
        return jsonify({"success": False, "error": "Неверный Email или пароль"}), 400

    session.clear()

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE email = ?', (email,))
        user = cursor.fetchone()

        if user and check_password_hash(user['password'], password):
            tv = int(user['token_version']) if 'token_version' in user.keys() and user[
                'token_version'] is not None else 1
            # Сохраняем всё необходимое в сессию
            session['user_id'] = user['id']
            session['email'] = user['email']
            session['role'] = user['role']  # Теперь роль 'superadmin' или 'manager' сохранится
            session['tv'] = tv
            session.permanent = True

            return jsonify({
                "success": True,
                "user": {
                    "id": user['id'],
                    "name": user['name'],
                    "surname": user['surname'],
                    "phone": user['phone'],
                    "email": user['email'],
                    "role": user['role']
                }
            })
        else:
            return jsonify({"success": False, "error": "Неверный Email или пароль"})

@app.route('/api/logout', methods=['POST'])
def api_logout():
    cookie_name = app.config.get('SESSION_COOKIE_NAME', 'rb_session')
    before_uid = session.get('user_id')
    before_keys = list(session.keys())
    if before_uid:
        try:
            with sqlite3.connect(DB_NAME) as conn:
                conn.execute(
                    "UPDATE users SET token_version = COALESCE(token_version, 1) + 1 WHERE id = ?",
                    (before_uid,),
                )
                conn.commit()
        except Exception as e:
            print(f"[AUTH_LOGOUT] token_version bump error: {e}", flush=True)
    session.clear()
    session.modified = True
    print(
        f"[AUTH_LOGOUT] before_uid={before_uid} before_keys={before_keys} "
        f"after_keys={list(session.keys())} cookie_rb={bool(request.cookies.get(cookie_name))}",
        flush=True,
    )

    resp = jsonify({"success": True})
    secure = app.config.get('SESSION_COOKIE_SECURE', True)
    samesite = app.config.get('SESSION_COOKIE_SAMESITE', 'Lax')
    cookie_domain = app.config.get('SESSION_COOKIE_DOMAIN')

    delete_kwargs = {
        "path": "/",
        "secure": secure,
        "httponly": True,
        "samesite": samesite,
    }
    resp.delete_cookie(cookie_name, **delete_kwargs)
    if cookie_domain:
        resp.delete_cookie(cookie_name, domain=cookie_domain, **delete_kwargs)

    # Чистим cookie чата на сервере тоже (если ставилась сервером)
    resp.delete_cookie("rb_chat_session_id", path="/", secure=secure, samesite=samesite)

    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0, private"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp

# ОТПРАВКА КОДА (ТОЛЬКО EMAIL)
@app.route('/api/recover/send-code', methods=['POST'])
@limiter.limit("3 per minute") # Не больше 3 писем в минуту
def send_code():
    data = request.json
    email = data.get('email')  # Теперь ждем только email

    # 1. Ищем пользователя
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT id, name FROM users WHERE email = ?', (email,))
        user = cursor.fetchone()

    if not user:
        return jsonify({"success": False, "error": "Пользователь с таким Email не найден"})

    # 2. Генерируем код
    code = str(random.randint(1000, 9999))

    # 3. Отправляем письмо
    subject = "Код восстановления пароля | RadioBox"
    body = f"Здравствуйте, {user[1]}!\n\nВаш код для смены пароля: {code}\n\nНикому не сообщайте его."

    email_success = send_email_real(email, subject, body)

    if not email_success:
        return jsonify({"success": False, "error": "Ошибка отправки письма (см. консоль)"})

    # Возвращаем код для отладки
    return jsonify({"success": True, "debug_code": code})


@app.route('/api/recover/change-password', methods=['POST'])
def change_password():
    data = request.json
    email = data.get('email')
    new_pass = data.get('new_pass')

    hashed_pw = generate_password_hash(new_pass)  # <-- Хэшируем

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute(
            'UPDATE users SET password = ?, token_version = COALESCE(token_version, 1) + 1 WHERE email = ?',
            (hashed_pw, email),
        )
        conn.commit()

    return jsonify({"success": True})


@app.route('/api/user/orders', methods=['GET'])
@role_required('client', 'manager', 'superadmin')
def get_user_orders():
    email = session['email']
    referer = request.referrer or ""
    is_ukrainian = '/ua/' in referer
    status_col = "status_ua" if is_ukrainian else "status"

    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # Сначала убедимся, что таблица логов существует (на всякий случай)
            cursor.execute('''CREATE TABLE IF NOT EXISTS order_logs 
                (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER, 
                message_ru TEXT, message_ua TEXT, created_at TEXT)''')

            # Загружаем фото товаров (безопасно)
            cursor.execute("SELECT id, images_json FROM products")
            products_map = {}
            for p in cursor.fetchall():
                try:
                    imgs = json.loads(p['images_json']) if p['images_json'] else []
                    products_map[p['id']] = imgs[0] if imgs else None
                except:
                    products_map[p['id']] = None

            # Выбираем ВСЕ данные заказа
            cursor.execute(f'''
                SELECT id, created_at, {status_col} as status, total_price, items_json, 
                       delivery_method, delivery_address, payment_method, payment_status, ttn 
                FROM orders WHERE user_email = ? ORDER BY created_at DESC
            ''', (email,))

            rows = cursor.fetchall()
            orders = []
            for row in rows:
                # Тянем историю для каждого заказа
                cursor.execute(
                    "SELECT message_ru, message_ua, created_at FROM order_logs WHERE order_id = ? ORDER BY created_at DESC",
                    (row['id'],))
                logs = [dict(l) for l in cursor.fetchall()]

                items = []
                if row["items_json"]:
                    try:
                        items = json.loads(row["items_json"])
                    except:
                        items = []
                    for item in items:
                        prod_id = int(item.get('id', 0))
                        if prod_id in products_map:
                            item['image'] = products_map[prod_id]

                orders.append({
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "status": row["status"],
                    "total_price": row["total_price"],
                    "items": items,
                    "delivery": row["delivery_method"],
                    "address": row["delivery_address"],
                    "payment_method": row["payment_method"],
                    "payment_status": row["payment_status"],
                    "ttn": row["ttn"],
                    "logs": logs
                })
        return jsonify({"success": True, "orders": orders})
    except Exception as e:
        print(f"Ошибка в get_user_orders: {e}")
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/update_db_qty')
def update_db_structure():
    with sqlite3.connect(DB_NAME) as conn:
        try:
            conn.execute("ALTER TABLE products ADD COLUMN quantity INTEGER DEFAULT 0")
            return "Колонка quantity добавлена!"
        except:
            return "Колонка уже есть или ошибка."


@app.route('/create_order', methods=['POST'])
@limiter.limit("2 per hour") # Максимум 2 заказа в час с одного IP
def create_order():
    # 1. Получаем данные из формы (Вернул как в GitHub)
    phone = request.form.get('phone')
    name = request.form.get('name')
    surname = request.form.get('surname')
    address = request.form.get('full_address') or request.form.get('address')
    cart_json = request.form.get('cart_json')
    comment = request.form.get('comment')

    pay_status_raw = request.form.get('payment_status', 'unpaid')
    payment_status_human = "Оплачено" if pay_status_raw == 'paid' else "Не оплачено"

    raw_payment = request.form.get('payment')
    raw_delivery = request.form.get('delivery')
    delivery_method = request.form.get('delivery')

    delivery_labels = {'np': 'Нова Пошта', 'up': 'Укрпошта Стандарт', 'upe': 'Укрпошта Експрес', 'meest': 'Meest ПОШТА',
                       'self': 'Самовивіз'}
    delivery_display = delivery_labels.get(delivery_method, delivery_method)

    payment_labels = {'cod': 'Післяплата', 'seller_cashless': 'Безготівковий розрахунок',
                      'seller_privat': 'Оплата на рахунок ФОП', 'card_online': 'Оплата карткою Online'}
    payment_display = payment_labels.get(raw_payment, raw_payment)

    # Сбор города и отделения (Логика Prom.ua)
    city = ""
    city_ref = ""
    point = ""
    point_ref = ""

    if delivery_method == 'np':
        city = request.form.get('city_np', '')  # Берем готовую строку из фронтенда
        city_ref = request.form.get('city_ref_np', '')
        point = next((val for val in request.form.getlist('point_np') if val.strip()), '')
        point_ref = request.form.get('point_ref_np', '')
    elif delivery_method in ['up', 'upe', 'meest']:
        city = request.form.get(f'city_{delivery_method}', '')  # Берем готовую строку из фронтенда
        city_ref = request.form.get(f'city_ref_{delivery_method}', '')
        point = request.form.get(f'{delivery_method}_branch_text', '')

    full_delivery_info = f"{delivery_display}: {address}"
    order_id = random.randint(100000000, 999999999)

    # Если запрос каким-то образом связан с сессией сотрудника — игнорируем эту почту для заказа
    if session.get('role') in ['manager', 'superadmin']:
        user_email = request.form.get('email', '')
    else:
        user_email = request.form.get('email') or session.get('email', '')

    try:
        raw_items = json.loads(cart_json)
    except:
        raw_items = []

    if not raw_items:
        return "Ошибка: Корзина пуста", 400

    total_sum = 0
    items = []

    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # --- СЕРВЕРНАЯ ПРОВЕРКА КОРЗИНЫ (БЕЗОПАСНОСТЬ) ---
            for req_item in raw_items:
                prod_id = req_item.get('id')
                req_qty = int(req_item.get('qty', 0))

                if req_qty <= 0: continue

                cursor.execute("SELECT * FROM products WHERE id=?", (prod_id,))
                db_prod = cursor.fetchone()

                if not db_prod:
                    return f"Ошибка: Товар ID {prod_id} не найден в базе.", 400

                referer = request.headers.get('Referer', '')
                lang = (request.form.get('lang') or '').lower()
                is_ua = lang.startswith('ua') or lang.startswith('uk') or '/ua/' in referer

                if not db_prod['in_stock'] or db_prod['qty_stock'] < req_qty:
                    if is_ua:
                        prod_title = db_prod['title_ua'] or 'Товар'
                        msg = f"Помилка: Товар '{prod_title}' недоступний у запитуваній кількості (Залишок: {db_prod['qty_stock']})."
                    else:
                        prod_title = db_prod['title_ru'] or 'Товар'
                        msg = f"Ошибка: Товар '{prod_title}' недоступен в запрашиваемом количестве (Остаток: {db_prod['qty_stock']})."
                    return msg, 400

                actual_price = float(db_prod['price'])
                total_sum += actual_price * req_qty

                # Перезаписываем данные из базы, чтобы не доверять браузеру
                req_item['price'] = actual_price
                req_item['title'] = db_prod['title_ua']
                req_item['sku'] = db_prod['sku']
                req_item['category'] = db_prod['category']
                items.append(req_item)

            if not items:
                return "Ошибка: нет валидных товаров для заказа.", 400

            # Обновляем cart_json очищенными данными
            cart_json = json.dumps(items)

            initial_order_status = "Оплаченный" if pay_status_raw == 'paid' else "Новый"

            # ИСПРАВЛЕНО: Добавил delivery_method в INSERT, чтобы подтягивалось в профиль
            cursor.execute('''
                    INSERT INTO orders (
                    id, user_name, user_surname, user_phone, user_email,
                    delivery_method, delivery_address, payment_method, payment_status, 
                    comment, items_json, created_at, status, total_price, ttn
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                order_id, name, surname, phone, user_email,
                delivery_display, full_delivery_info, payment_display, payment_status_human,
                comment, cart_json, datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                initial_order_status, total_sum, ""
            ))

            # ПУНКТ 5: Логируем создание заказа
            cursor.execute("INSERT INTO order_logs (order_id, message_ru, message_ua, created_at) VALUES (?, ?, ?, ?)",
                           (order_id, "Заказ создан", "Замовлення створено",
                            datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

            # Списание со склада (твоя логика из GitHub)
            for item in items:
                cursor.execute(
                    "UPDATE products SET quantity = MAX(0, quantity - ?), qty_stock = MAX(0, qty_stock - ?), in_stock = CASE WHEN (quantity - ?) <= 0 THEN 0 ELSE 1 END WHERE id = ?",
                    (int(item.get('qty', 0)), int(item.get('qty', 0)), int(item.get('qty', 0)), item.get('id')))
            conn.commit()

            # Получаем метки из формы (с фоллбэком на сессию Flask)
            utm_session = session.get('utm_data', {})
            gclid_val = request.form.get('gclid') or utm_session.get('gclid', '')
            utm_source_val = request.form.get('utm_source') or utm_session.get('utm_source', '')

            # Интеграция CRM (Вернул переменные как были)
            crm_data = {
                'name': f"{name} {surname}", 'phone': phone, 'delivery': delivery_display,
                'address': address, 'city': city, 'point': point,
                'city_ref': city_ref, 'point_ref': point_ref,
                'payment': payment_display, 'comment': comment, 'email': user_email,
                'gclid': gclid_val,
                'utm_source': utm_source_val
            }

            crm_id_from_api = send_to_keepincrm(order_id, crm_data, items, total_sum)

            if crm_id_from_api:
                cursor.execute("UPDATE orders SET crm_id = ? WHERE id = ?", (crm_id_from_api, order_id))
                conn.commit()


    except sqlite3.IntegrityError:
        return create_order()
    except Exception as e:
        return f"Ошибка: {e}", 500

    # === ИСПРАВЛЕННЫЙ КОД ДЛЯ GA4 ===
    ga4_items = []
    for item in items:
        ga4_items.append({
            "item_id": str(item.get('sku') or item.get('id', '')),
            "item_name": str(item.get('title', '')),
            "price": float(item.get('price', 0)),
            "quantity": int(item.get('qty', 1)),
            "item_category": str(item.get('category', 'general'))
        })

    session['purchase_data'] = {
        "transaction_id": str(order_id),
        "value": float(total_sum),
        "currency": "UAH",
        "shipping": 0,
        "items_json": json.dumps(ga4_items, ensure_ascii=False)
    }
    print("GA4 DATA READY:", session['purchase_data'])
    # === КОНЕЦ ===

    referer = request.referrer or ""
    lang = '/ua/' if '/ua/' in referer else '/ru/'

    # ЕСЛИ ЗАПРОС ПРИШЕЛ ЧЕРЕЗ AJAX (JS fetch), ОТДАЕМ JSON
    if request.headers.get('Accept') == 'application/json':
        return jsonify({
            "success": True,
            "order_id": order_id,
            "redirect_url": f'{lang}order-success.html?order_id={order_id}'
        })

    # СТАНДАРТНЫЙ ПЕРЕХОД (Резерв)
    return redirect(f'{lang}order-success.html?order_id={order_id}')

# === API: ОПЛАТА ЗАКАЗА (ОБНОВЛЕНИЕ СТАТУСА) ===
@app.route('/api/pay_order', methods=['POST'])
def pay_order_api():
    data = request.json
    order_id = data.get('order_id')

    if not order_id:
        return jsonify({"success": False, "error": "No ID"})

    try:
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            # Просто проверяем, успел ли уже выполниться фоновый callback от серверов банка
            cursor.execute("SELECT payment_status FROM orders WHERE id = ?", (order_id,))
            row = cursor.fetchone()

            if row and row[0] in ['paid', 'Оплачено']:
                return jsonify({"success": True, "message": "Payment verified by server"})
            else:
                # Если сервер еще не получил callback от банка, возвращаем статус ожидания
                return jsonify({"success": False, "error": "Payment pending confirmation"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

# === API: ОТМЕНА ЗАКАЗА ===
@app.route('/api/cancel_order', methods=['POST'])
def cancel_order_api():
    data = request.json
    order_id = data.get('order_id')
    if not order_id:
        return jsonify({"success": False, "error": "No ID"})

    try:
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            # 1. Получаем crm_id заказа из новой колонки
            cursor.execute('SELECT crm_id, items_json, status FROM orders WHERE id = ?', (order_id,))
            row = cursor.fetchone()
            if not row or row[2] == "Отменен":
                return jsonify({"success": True, "message": "Order not found or already cancelled"})

            crm_id, items_json = row[0], row[1]
            current_status = row[2]

            # === ЛОГИКА ВОЗВРАТА НА СКЛАД ===
            if items_json:
                try:
                    items = json.loads(items_json)
                    for item in items:
                        prod_id = item.get('id')
                        qty_to_return = int(item.get('qty', 0))

                        # Прибавляем товар обратно и восстанавливаем флаг наличия
                        cursor.execute("""
                                        UPDATE products 
                                        SET quantity = quantity + ?, 
                                            qty_stock = qty_stock + ?,
                                            in_stock = 1
                                        WHERE id = ?
                                    """, (qty_to_return, qty_to_return, prod_id))
                except Exception as e:
                    print(f"Ошибка парсинга товаров при отмене: {e}")

            # Обновляем статус в локальной БД (обе колонки: RU и UA)
            cursor.execute('UPDATE orders SET status = ?, status_ua = ? WHERE id = ?',
                           ("Отменен", "Скасовано", order_id))
            conn.commit()

        # 3. Синхронизация с KeepinCRM
        if crm_id:
            api_token = get_setting('crm_api_key')
            if api_token:
                # Используем crm_id для формирования URL
                url = f'https://api.keepincrm.com/v1/agreements/{crm_id}'
                headers = {
                    'X-Auth-Token': api_token.strip(),
                    'Content-Type': 'application/json'
                }

                # Используем stage_id вместо status_id
                payload = {'stage_id': 7}

                # Отправляем PATCH запрос для частичного обновления сделки
                crm_res = requests.patch(url, json=payload, headers=headers, timeout=10)
                if crm_res.status_code == 200:
                    print(f"✅ Статус заказа {order_id} в CRM изменен на этап 8 (stage_id)")
                else:
                    print(f"⚠️ Ошибка CRM при отмене: {crm_res.text}")

        return jsonify({"success": True})
    except Exception as e:
        print(f"Ошибка отмены: {e}")
        return jsonify({"success": False, "error": str(e)})


# === РОУТЫ АДМИНКИ ===

# 1. Корневой редирект (если зашли просто на /admin)
@app.route('/admin')
def admin_root():
    # Проверяем роль вместо старого флага
    if session.get('role') in ['manager', 'superadmin']:
        return redirect('/admin/ru/dashboard')
    return redirect('/admin/ru/login')


# 2. Универсальный ВХОД (Логин)
@app.route('/admin/<lang>/login', methods=['GET', 'POST'])
@limiter.limit("3 per minute") # Сюда тоже ставим лимит
def admin_login_lang(lang):
    if lang not in ['ru', 'ua']: return redirect('/admin/ru/login')
    error = None
    if request.method == 'POST':
        session.clear()
        email = request.form.get('login') # В форме это поле называется 'login'
        password = request.form.get('password')

        with sqlite3.connect(DB_NAME) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            # Ищем только тех, кто имеет право заходить в админку
            cursor.execute("SELECT * FROM users WHERE email = ? AND role IN ('manager', 'superadmin')", (email,))
            user = cursor.fetchone()

            if user and check_password_hash(user['password'], password):
                sound_enabled = int(user['sound_enabled']) if 'sound_enabled' in user.keys() and user[
                    'sound_enabled'] is not None else 1
                tv = int(user['token_version']) if 'token_version' in user.keys() and user[
                    'token_version'] is not None else 1
                session['user_id'] = user['id']
                session['email'] = user['email']
                session['role'] = user['role']
                session['tv'] = tv
                session['chat_sound_enabled'] = bool(sound_enabled)
                session.permanent = True
                return redirect(f'/admin/{lang}/dashboard')
            else:
                error = "Невірний логін або пароль" if lang == 'ua' else "Неверный логин или пароль"

    try:
        with open(f'admin/{lang}/admin_login.html', 'r', encoding='utf-8') as f:
            return render_template_string(f.read(), error=error)
    except FileNotFoundError:
        return f"Error: File admin/{lang}/admin_login.html not found!"

@app.route('/admin/<path:filename>')
@limiter.exempt
def serve_admin_static_files(filename):
    return send_from_directory('admin', filename)

# 3. Выход
@app.route('/admin/logout')
def admin_logout():
    cookie_name = app.config.get('SESSION_COOKIE_NAME', 'rb_session')
    cookie_domain = app.config.get('SESSION_COOKIE_DOMAIN')
    secure = app.config.get('SESSION_COOKIE_SECURE', True)
    samesite = app.config.get('SESSION_COOKIE_SAMESITE', 'Lax')

    uid = session.get('user_id')
    if uid:
        try:
            with sqlite3.connect(DB_NAME) as conn:
                conn.execute(
                    "UPDATE users SET token_version = COALESCE(token_version, 1) + 1 WHERE id = ?",
                    (uid,),
                )
                conn.commit()
        except Exception as e:
            print(f"[ADMIN_LOGOUT] token_version bump error: {e}", flush=True)
    session.clear()
    session.modified = True

    resp = redirect('/admin/ru/login')
    delete_kwargs = {
        "path": "/",
        "secure": secure,
        "httponly": True,
        "samesite": samesite,
    }
    resp.delete_cookie(cookie_name, **delete_kwargs)
    if cookie_domain:
        resp.delete_cookie(cookie_name, domain=cookie_domain, **delete_kwargs)

    resp.delete_cookie("rb_chat_session_id", path="/", secure=secure, samesite=samesite)
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0, private"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp

# === АДМИНКА: СТРАНИЦЫ И API ===

# ДАШБОРД (с учетом языка)
@app.route('/admin/<lang>/dashboard')
@role_required('manager', 'superadmin')
def admin_dashboard(lang):
    if lang not in ['ru', 'ua']: return redirect('/admin/ru/dashboard')

    try:
        with open(f'admin/{lang}/dashboard.html', 'r', encoding='utf-8') as f:
            return render_template_string(f.read())
    except FileNotFoundError:
        return f"Error: File admin/{lang}/dashboard.html not found!"


# === API: АДМИНКА - СПИСОК ЗАКАЗОВ С ФИЛЬТРАМИ ===
@app.route('/api/admin/orders', methods=['GET'])
@role_required('manager', 'superadmin')
def admin_get_orders():

    # 1. Получаем параметры фильтрации
    search = request.args.get('search', '').strip()
    status_filter = request.args.get('status', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')

    # 2. Параметры сортировки
    sort_by = request.args.get('sort_by', 'date')  # id, date, client, total, status
    sort_dir = request.args.get('sort_dir', 'desc')

    # 3. Строим SQL запрос
    query = "SELECT * FROM orders WHERE 1=1"
    params = []

    # -- Поиск (ID, Имя, Фамилия, Телефон, ТТН) --
    if search:
        query += """ AND (
            id LIKE ? OR 
            user_name LIKE ? OR 
            user_surname LIKE ? OR 
            user_phone LIKE ? OR 
            ttn LIKE ?
        )"""
        term = f"%{search}%"
        params.extend([term, term, term, term, term])

    # -- Фильтр по статусу --
    if status_filter:
        query += " AND status = ?"
        params.append(status_filter)

    # -- Фильтр по дате --
    if date_from:
        query += " AND created_at >= ?"
        params.append(date_from + " 00:00:00")
    if date_to:
        query += " AND created_at <= ?"
        params.append(date_to + " 23:59:59")

    # -- Сортировка --
    direction = "DESC" if sort_dir == 'desc' else "ASC"

    if sort_by == 'id':
        query += f" ORDER BY id {direction}"
    elif sort_by == 'client':
        query += f" ORDER BY user_name {direction}, user_surname {direction}"
    elif sort_by == 'total':
        query += f" ORDER BY total_price {direction}"
    elif sort_by == 'status':
        query += f" ORDER BY status {direction}"
    else:
        # По умолчанию - по дате
        query += f" ORDER BY created_at {direction}"

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Собираем данные о товарах (артикулы и фото)
        cursor.execute("SELECT id, sku, images_json FROM products")
        products_map = {
            p['id']: {'sku': p['sku'], 'image': (json.loads(p['images_json'])[0] if p['images_json'] else None)} for p
            in cursor.fetchall()}

        cursor.execute(query, tuple(params))  # 'query' и 'params' должны быть сформированы выше
        rows = cursor.fetchall()

        orders = []
        for row in rows:
            items = []
            if row["items_json"]:
                try:
                    items = json.loads(row["items_json"])
                    for item in items:
                        p_info = products_map.get(int(item.get('id', 0)), {})
                        item['sku'] = p_info.get('sku', '')
                        item['image'] = p_info.get('image', '')
                except:
                    pass

            orders.append({
                "id": row["id"],
                "name": f"{row['user_name']} {row['user_surname']}",
                "phone": row["user_phone"],
                "total": row["total_price"],
                # Используем прямое обращение по ключу, БЕЗ .get()
                "status": row["status"],
                "status_ua": row["status_ua"] if "status_ua" in row.keys() else "",
                "date": row["created_at"],
                "payment": row["payment_method"],
                "pay_status": row["payment_status"],
                "delivery": row["delivery_method"] or "",
                "address": row["delivery_address"] or "",
                "ttn": row["ttn"] or "",
                "comment": row["comment"] or "",
                "items": items
            })

    return jsonify({"success": True, "orders": orders})

# === API: АДМИНКА - СОХРАНИТЬ ТТН ===
@app.route('/api/admin/order/ttn', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_save_ttn():

    data = request.json
    order_id = data.get('id')
    ttn_value = data.get('ttn')

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()

        # 1. Запись в историю изменений (чтобы появилось в профиле)
        log_ru = f"Добавлен ТТН: {ttn_value}"
        log_ua = f"Додано ТТН: {ttn_value}"
        cursor.execute("INSERT INTO order_logs (order_id, message_ru, message_ua, created_at) VALUES (?, ?, ?, ?)",
                       (order_id, log_ru, log_ua, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

        # 2. Обновление ТТН в основной таблице заказов
        cursor.execute("UPDATE orders SET ttn = ? WHERE id = ?", (ttn_value, order_id))
        conn.commit()

    return jsonify({"success": True})


@app.route('/api/admin/order/status', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_update_status():

    data = request.json
    order_id = data.get('id')
    new_status_ru = data.get('status')

    # Находим украинский перевод статуса
    new_status_ua = new_status_ru
    for stage in CRM_STAGE_MAP.values():
        if stage['ru'] == new_status_ru:
            new_status_ua = stage['ua']
            break

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # 1. Получаем email для уведомления
        cursor.execute("SELECT user_email FROM orders WHERE id = ?", (order_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"success": False, "error": "Order not found"}), 404

        user_email = row['user_email']

        # 2. ПУНКТ 5: Запись изменения статуса в историю
        log_msg_ru = f"Статус изменен на: {new_status_ru}"
        log_msg_ua = f"Статус змінено на: {new_status_ua}"
        cursor.execute("INSERT INTO order_logs (order_id, message_ru, message_ua, created_at) VALUES (?, ?, ?, ?)",
                       (order_id, log_msg_ru, log_msg_ua, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

        # 3. Обновление статусов (RU и UA) в заказе
        cursor.execute("UPDATE orders SET status = ?, status_ua = ? WHERE id = ?",
                       (new_status_ru, new_status_ua, order_id))
        conn.commit()

    # 4. Отправка письма (твоя логика)
    if new_status_ru == "Планируется повторный звонок" and user_email:
        subject = "Підтвердження замовлення"
        body = (
            "Добрий день! Наш менеджер не зміг додзвонитися до Вас для підтвердження замовлення. "
            "Будь ласка зателефонуйте нам по номеру: +380930728887, або зв'яжіться з нами через Viber.\n\n"
            "RadioBox"
        )
        send_email_real(user_email, subject, body)

    return jsonify({"success": True})

# === API: ПОЛУЧИТЬ НАСТРОЙКИ ===
@app.route('/api/admin/settings', methods=['GET'])
@role_required('superadmin')
def admin_get_settings():
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM settings").fetchall()
        # Превращаем в объект {key: value}
        settings = {row['key']: row['value'] for row in rows}
    return jsonify({"success": True, "settings": settings})


# === API: СОХРАНИТЬ НАСТРОЙКИ ===
@app.route('/api/admin/settings', methods=['POST'])
@role_required('superadmin')
def admin_save_settings():
    data = request.json
    with sqlite3.connect(DB_NAME) as conn:
        for key, value in data.items():
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
        conn.commit()
    return jsonify({"success": True})


# === API: СПИСОК БЭКАПОВ ===
@app.route('/api/admin/backups', methods=['GET'])
@role_required('superadmin')
def admin_list_backups():
    if not os.path.exists('backups'):
        return jsonify({"success": True, "backups": []})

    files = sorted(os.listdir('backups'), reverse=True)  # Новые сверху
    return jsonify({"success": True, "backups": files})


# === API: ВОССТАНОВИТЬ БЭКАП ===
@app.route('/api/admin/backup/restore', methods=['POST'])
@role_required('superadmin')
def admin_restore_backup():
    filename = request.json.get('filename')
    backup_path = os.path.join('backups', filename)

    if os.path.exists(backup_path):
        try:
            # Копируем бэкап поверх основной базы
            # ВАЖНО: Это сработает, если SQLite не залочена жестко. В Flask обычно ок.
            shutil.copy(backup_path, DB_NAME)
            print(f"[Restore] База восстановлена из {filename}")
            return jsonify({"success": True})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)})

    return jsonify({"success": False, "error": "File not found"})


# === РОУТ ДЛЯ robots.txt (ПУБЛИЧНЫЙ) ===
@app.route('/robots.txt')
def serve_robots():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key='robots_txt'")
        row = cursor.fetchone()
        content = row[0] if row else "User-agent: *\nDisallow: /admin"

    from flask import Response
    return Response(content, mimetype='text/plain')


@app.route('/sitemap.xml')
def sitemap():
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # 1. Получаем домен из настроек
        cursor.execute("SELECT value FROM settings WHERE key = 'site_url'")
        domain_row = cursor.fetchone()
        domain = domain_row[0].rstrip('/') if domain_row and domain_row[0] else "https://radio-box.com.ua"

        urls = []

        # Канонические корни главных страниц для языковых разделов
        urls.append(f"{domain}/ru/")
        urls.append(f"{domain}/ua/")

        # 2. Основные статические страницы (без index.html)
        static_pages = [
            'about.html', 'contacts.html', 'delivery.html',
            'offer.html', 'privacy_policy.html', 'return_policy.html',
            'products.html', 'reviews.html'
        ]
        for lang in ['ru', 'ua']:
            for page in static_pages:
                urls.append(f"{domain}/{lang}/{page}")

        # 3. Ссылки на категории
        cursor.execute("SELECT slug FROM categories")
        for row in cursor.fetchall():
            urls.append(f"{domain}/ru/type_of_product.html?cat={row['slug']}")
            urls.append(f"{domain}/ua/type_of_product.html?cat={row['slug']}")

        # 4. Ссылки на товары (только видимые и не удаленные)
        cursor.execute("SELECT id FROM products WHERE is_visible = 1 AND deleted_at IS NULL")
        for row in cursor.fetchall():
            urls.append(f"{domain}/ru/product.html?id={row['id']}")
            urls.append(f"{domain}/ua/product.html?id={row['id']}")

    # 5. Формируем XML-ответ
    xml = ['<?xml version="1.0" encoding="UTF-8"?>']
    xml.append('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">')

    for url in urls:
        xml.append('  <url>')
        xml.append(f'    <loc>{url}</loc>')
        xml.append('    <changefreq>weekly</changefreq>')
        xml.append('  </url>')

    xml.append('</urlset>')

    # Импортировать Response не нужно, он у тебя уже импортирован в начале файла
    return Response('\n'.join(xml), mimetype='application/xml')

# === СТРАНИЦА НАСТРОЕК ===
@app.route('/admin/<lang>/settings')
@role_required('superadmin')
def admin_settings_page(lang):
    if lang not in ['ru', 'ua']: return redirect('/admin/ru/settings')
    return send_from_directory(f'admin/{lang}', 'settings.html')


# === НАСТРОЙКИ ЗАГРУЗКИ ===
UPLOAD_FOLDER = 'assets/products'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'mp4', 'webm', 'mov', 'avi', 'mkv'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# === РОУТ: СТРАНИЦА ТОВАРОВ ===
@app.route('/admin/<lang>/products')
@role_required('manager', 'superadmin')
def admin_products(lang):
    if lang not in ['ru', 'ua']: return redirect('/admin/ru/products')

    try:
        with open(f'admin/{lang}/products.html', 'r', encoding='utf-8') as f:
            return render_template_string(f.read())
    except FileNotFoundError:
        return f"Error: File admin/{lang}/products.html not found!"


# === API: СПИСОК ТОВАРОВ С ФИЛЬТРАМИ И СОРТИРОВКОЙ ===
@app.route('/api/admin/products', methods=['GET'])
@role_required('manager', 'superadmin')
def admin_get_products_api():

    # Параметры из URL
    show_deleted = request.args.get('show_deleted') == '1'
    cat_filter = request.args.get('category', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')

    # Сортировка: def (по умолчанию/позиции), price, date, name, sku, stock
    sort_by = request.args.get('sort_by', 'def')
    sort_dir = request.args.get('sort_dir', 'asc')  # asc / desc

    # Базовый запрос
    query = "SELECT * FROM products WHERE "
    params = []

    # 1. Условие удаленности
    if show_deleted:
        query += "deleted_at IS NOT NULL"
    else:
        query += "deleted_at IS NULL"

    if cat_filter:
        # 1. Получаем список всех дочерних категорий (включая саму выбранную)
        with sqlite3.connect(DB_NAME) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            all_cats = cursor.execute("SELECT slug, parent_slug FROM categories").fetchall()

            # Рекурсивная функция для поиска всех "потомков"
            def get_all_descendants(target_slug):
                descendants = [target_slug]
                for cat in all_cats:
                    if cat['parent_slug'] == target_slug:
                        descendants.extend(get_all_descendants(cat['slug']))
                return list(set(descendants))  # Убираем дубликаты

            relevant_slugs = get_all_descendants(cat_filter)

        # 2. Формируем запрос с оператором IN
        placeholders = ', '.join(['?'] * len(relevant_slugs))
        query += f" AND category IN ({placeholders})"
        params.extend(relevant_slugs)

    if date_from:
        query += " AND created_at >= ?"
        params.append(date_from + " 00:00:00")

    if date_to:
        query += " AND created_at <= ?"
        params.append(date_to + " 23:59:59")

    # 3. Сортировка
    if show_deleted:
        # В корзине сортируем просто по дате удаления
        query += " ORDER BY deleted_at DESC"
    else:
        # Валидация направления сортировки во избежание инъекций
        direction = "DESC" if sort_dir == 'desc' else "ASC"

        if sort_by == 'price':
            query += f" ORDER BY price {direction}"
        elif sort_by == 'date':
            query += f" ORDER BY created_at {direction}"
        elif sort_by == 'name':
            query += f" ORDER BY title_ru {direction}"
        elif sort_by == 'sku':
            query += f" ORDER BY sku {direction}"
        elif sort_by == 'stock':
            query += f" ORDER BY in_stock {direction}"
        else:
            # Сначала группируем по Категории, потом сортируем по Позиции
            # Это важно, чтобы заголовки не дублировались!
            query += f" ORDER BY category ASC, position ASC"

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()

        products = []
        for row in rows:
            p = dict(row)
            try:
                p['images'] = json.loads(row['images_json'])
                p['image'] = p['images'][0] if p['images'] else ''
            except:
                p['images'] = []
                p['image'] = ''
            products.append(p)

    return jsonify({"success": True, "products": products})

# === API: ДОБАВИТЬ / ОБНОВИТЬ ТОВАР ===
@app.route('/api/admin/product/save', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_save_product_api():
    data = request.json

    pid = data.get('id')
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Основные поля
    sku = data.get('sku')
    title_ru = data.get('title_ru')
    title_ua = data.get('title_ua') or title_ru
    brand = data.get('brand', '')
    desc_ru = data.get('description_ru', '')
    desc_ua = data.get('description_ua', '')
    price = float(data.get('price', 0))
    in_stock = int(data.get('in_stock', 1))

    # --- Получаем количество из фронтенда ---
    qty = int(data.get('qty_stock', 0))

    unit_type = data.get('unit_type', 'pcs')
    category = data.get('category')
    subcategory = data.get('subcategory', '')
    images = json.dumps(data.get('images', []))
    on_index = int(data.get('on_index', 0))

    seo_title = data.get('seo_title', '')
    seo_desc = data.get('seo_description', '')

    seo_title_ua = data.get('seo_title_ua', '')
    seo_desc_ua = data.get('seo_description_ua', '')

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        if pid:
            # Обновляем и quantity, и qty_stock, чтобы данные везде были актуальны
            cursor.execute('''
                UPDATE products SET 
                sku=?, title_ru=?, title_ua=?, description_ru=?, description_ua=?, 
                price=?, in_stock=?, quantity=?, qty_stock=?, category=?, subcategory=?, 
                images_json=?, on_index=?, seo_title=?, seo_description=?, 
                seo_title_ua=?, seo_description_ua=?, unit_type=?, brand=?
                WHERE id=?
            ''', (
                sku, title_ru, title_ua, desc_ru, desc_ua,
                price, in_stock, qty, qty, category, subcategory,
                images, on_index, seo_title, seo_desc,
                seo_title_ua, seo_desc_ua,
                unit_type, brand, pid
            ))
        else:
            # При создании нового товара
            cursor.execute("SELECT MAX(position) FROM products WHERE category=?", (category,))
            res = cursor.fetchone()
            max_pos = res[0] if res and res[0] is not None else 0
            pos = max_pos + 1

            cursor.execute('''
                INSERT INTO products (
                    sku, title_ru, title_ua, description_ru, description_ua, 
                    price, in_stock, quantity, qty_stock, category, subcategory, 
                    images_json, on_index, position, created_at, seo_title, 
                    seo_description, seo_title_ua, seo_description_ua, unit_type, brand
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                sku, title_ru, title_ua, desc_ru, desc_ua,
                price, in_stock, qty, qty, category, subcategory,
                images, on_index, pos, created_at, seo_title,
                seo_desc, seo_title_ua, seo_desc_ua, unit_type, brand
            ))
            pid = cursor.lastrowid

        conn.commit()
    return jsonify({"success": True, "id": pid})

# === API: ПРИНУДИТЕЛЬНОЕ ВОССТАНОВЛЕНИЕ КАТЕГОРИЙ И ПОДКАТЕГОРИЙ ===
@app.route('/api/admin/fix_categories', methods=['GET'])
@role_required('superadmin')
def fix_categories_route():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()

        # 1. Очищаем таблицу (чтобы создать структуру начисто)
        cursor.execute("DELETE FROM categories")

        # 2. ОСНОВНЫЕ КАТЕГОРИИ
        # (slug, ru, ua)
        main_cats = [
            ('solder', 'Паяльное оборудование', 'Паяльне обладнання'),
            ('meas', 'Измерительные приборы', 'Вимірювальні прилади'),
            ('osc', 'Осциллографы', 'Осцилографи'),
            ('prog', 'Программаторы', 'Програматори'),
            ('repair', 'Инструменты', 'Інструменти'),
            ('consum', 'Расходные материалы', 'Витратні матеріали'),
            ('rmods', 'Модули', 'Модулі'),
            ('rparts', 'Радиодетали', 'Радіодеталі'),
            ('psu', 'Источники питания', 'Джерела живлення'),
            ('cables', 'Кабели', 'Кабелі')
        ]

        # Вставляем основные
        for idx, (slug, ru, ua) in enumerate(main_cats):
            cursor.execute("INSERT INTO categories (slug, title_ru, title_ua, position) VALUES (?, ?, ?, ?)",
                           (slug, ru, ua, idx))

        # 3. ПОДКАТЕГОРИИ
        # (slug, parent_slug, ru, ua)
        sub_cats = [
            # Радиомодули (rmods)
            ('converters', 'rmods', 'Преобразователи напряжения', 'Перетворювачі напруги'),

            # Радиодетали (rparts)
            ('resistors', 'rparts', 'Резисторы', 'Резистори'),
            ('potentiometers', 'rparts', 'Потенциометры', 'Потенціометри'),
            ('capacitors', 'rparts', 'Конденсаторы', 'Конденсатори'),
            ('transistors', 'rparts', 'Транзисторы', 'Транзистори'),
            ('leds', 'rparts', 'Светодиоды', 'Світлодіоди'),
            ('diodes', 'rparts', 'Диоды', 'Діоди'),
            ('zener', 'rparts', 'Стабилитроны', 'Стабілітрони'),
            ('ics', 'rparts', 'Интегральные микросхемы', 'Інтегральні мікросхеми'),
            ('switches', 'rparts', 'Переключатели', 'Перемикачі'),
            ('quartz', 'rparts', 'Кварцевые резонаторы', 'Кварцові резонатори')
        ]

        # Вставляем подкатегории
        for idx, (slug, parent, ru, ua) in enumerate(sub_cats):
            cursor.execute(
                "INSERT INTO categories (slug, parent_slug, title_ru, title_ua, position) VALUES (?, ?, ?, ?, ?)",
                (slug, parent, ru, ua, idx))

        conn.commit()

    return "Структура категорий и подкатегорий успешно создана! Обновите админку."

# === API: ЗАГРУЗКА КАРТИНКИ ===
@app.route('/api/admin/upload', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_upload_file():
    if 'file' not in request.files:
        return jsonify({"success": False, "error": "No file part"})

    file = request.files['file']
    if file.filename == '':
        return jsonify({"success": False, "error": "No selected file"})

    if file and allowed_file(file.filename):
        # Создаем папку, если нет
        if not os.path.exists(app.config['UPLOAD_FOLDER']):
            os.makedirs(app.config['UPLOAD_FOLDER'])

        filename = secure_filename(file.filename)
        # Добавляем timestamp, чтобы имена не совпадали
        ts = int(datetime.now().timestamp())
        filename = f"{ts}_{filename}"

        # Сохраняем
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        # Возвращаем путь для веба (assets/products/...)
        web_path = f"/assets/products/{filename}"
        return jsonify({"success": True, "path": web_path})

    return jsonify({"success": False, "error": "Invalid file type"})


# === API: СКРЫТЬ / ПОКАЗАТЬ ТОВАР ===
@app.route('/api/admin/product/visibility', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_product_visibility():
    data = request.json
    pid = data.get('id')
    is_visible = data.get('is_visible')  # 1 или 0

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE products SET is_visible = ? WHERE id = ?", (is_visible, pid))
        conn.commit()

    return jsonify({"success": True})


# === API: ПУБЛИЧНЫЙ СПИСОК ТОВАРОВ (ДЛЯ МАГАЗИНА) ===
@app.route('/api/products', methods=['GET'])
@limiter.exempt
def get_public_products():
    now = time.time()

    # Если кэш свежий, отдаем его мгновенно, не трогая базу данных!
    if CATALOG_CACHE["data"] and (now - CATALOG_CACHE["updated_at"] < CACHE_TTL):
        return CATALOG_CACHE["data"]

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.*, c.title_ru as cat_title_ru, c.title_ua as cat_title_ua
            FROM products p
            LEFT JOIN categories c ON p.category = c.slug
            WHERE p.is_visible = 1 AND p.deleted_at IS NULL 
            ORDER BY p.position ASC, p.id DESC
        """)
        rows = cursor.fetchall()

        products = []
        for row in rows:
            p = dict(row)
            try:
                p['images'] = json.loads(row['images_json'])
                p['image'] = p['images'][0] if p['images'] else ''
            except:
                p['images'] = []
                p['image'] = ''

            products.append(p)

    # Сериализуем и сохраняем в кэш перед отправкой
    response = jsonify({"success": True, "items": products})
    CATALOG_CACHE["data"] = response
    CATALOG_CACHE["updated_at"] = now

    return response


@app.route('/api/check_stock', methods=['POST'])
@limiter.limit("30 per minute")
def check_stock():
    product_ids = request.json.get('ids', [])
    if not product_ids:
        return jsonify({"success": True, "stock": {}})

    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.row_factory = sqlite3.Row
            placeholders = ','.join(['?'] * len(product_ids))

            cursor = conn.execute(
                f"SELECT id, in_stock, qty_stock FROM products WHERE id IN ({placeholders})",
                product_ids
            )

            stock_data = {
                str(row['id']): {"in_stock": row['in_stock'], "qty_stock": row['qty_stock']}
                for row in cursor.fetchall()
            }

            return jsonify({"success": True, "stock": stock_data})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

# Мягкое удаление (в корзину)
@app.route('/api/admin/product/delete', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_delete_product():
    data = request.json
    deleted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("UPDATE products SET deleted_at = ? WHERE id = ?", (deleted_at, data.get('id')))
        conn.commit()
    return jsonify({"success": True})


# Восстановление из корзины
@app.route('/api/admin/product/restore', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_restore_product():
    data = request.json
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("UPDATE products SET deleted_at = NULL WHERE id = ?", (data.get('id'),))
        conn.commit()
    return jsonify({"success": True})


# Сортировка (Вверх/Вниз)
@app.route('/api/admin/product/move', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_move_product():
    data = request.json
    pid = data.get('id')
    direction = data.get('direction')  # 'up' or 'down'

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # 1. Получаем текущий товар
        curr = cursor.execute("SELECT id, category, position FROM products WHERE id=?", (pid,)).fetchone()
        if not curr: return jsonify({"success": False})

        cat = curr['category']
        pos = curr['position']

        # 2. Ищем соседа
        if direction == 'up':
            neighbor = cursor.execute(
                "SELECT id, position FROM products WHERE category=? AND position < ? ORDER BY position DESC LIMIT 1",
                (cat, pos)).fetchone()
        else:
            neighbor = cursor.execute(
                "SELECT id, position FROM products WHERE category=? AND position > ? ORDER BY position ASC LIMIT 1",
                (cat, pos)).fetchone()

        # 3. ЕСЛИ СОСЕД НЕ НАЙДЕН (или позиции сломаны/дублируются), запускаем "ЛЕЧЕНИЕ" нумерации
        if not neighbor:
            # Пересчитываем позиции для ВСЕЙ категории по порядку ID
            products = cursor.execute("SELECT id FROM products WHERE category=? ORDER BY position ASC, id ASC",
                                      (cat,)).fetchall()
            for index, prod in enumerate(products):
                cursor.execute("UPDATE products SET position = ? WHERE id = ?", (index * 10, prod['id']))
            conn.commit()

            # После лечения пробуем найти соседа еще раз (рекурсивно, но 1 раз)
            # Но проще просто вернуть success=True, чтобы фронт обновился и подтянул новые позиции
            return jsonify({"success": True, "message": "Positions fixed"})

        # 4. Если сосед найден, меняемся местами
        if neighbor:
            cursor.execute("UPDATE products SET position=? WHERE id=?", (neighbor['position'], curr['id']))
            cursor.execute("UPDATE products SET position=? WHERE id=?", (curr['position'], neighbor['id']))
            conn.commit()

    return jsonify({"success": True})

@app.route('/api/admin/product/index', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_product_index_toggle():
    data = request.json
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("UPDATE products SET on_index = ? WHERE id = ?", (data['on_index'], data['id']))
        conn.commit()
    return jsonify({"success": True})


# === API: УНИВЕРСАЛЬНАЯ СОРТИРОВКА (DRAG-AND-DROP) ===
@app.route('/api/admin/reorder', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_reorder_general():
    data = request.json
    items = data.get('items', [])

    if not items:
        # Поддержка старого формата (если вдруг придет просто ids)
        if 'ids' in data:
            old_ids = data['ids']
            with sqlite3.connect(DB_NAME) as conn:
                for idx, pid in enumerate(old_ids):
                    conn.execute("UPDATE products SET position = ? WHERE id = ?", (idx, pid))
                conn.commit() # <--- ДОБАВИТЬ ЯВНЫЙ КОММИТ
            return jsonify({"success": True})
        return jsonify({"success": True})

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()

        for index, item in enumerate(items):
            pid = item.get('id')
            new_cat = item.get('cat')

            if new_cat:
                cursor.execute("UPDATE products SET position = ?, category = ? WHERE id = ?", (index, new_cat, pid))
            else:
                cursor.execute("UPDATE products SET position = ? WHERE id = ?", (index, pid))

        conn.commit()

    return jsonify({"success": True})

# === API: ПОЛУЧИТЬ КАТЕГОРИИ (ДЕРЕВОМ) ===
@app.route('/api/categories', methods=['GET'])
@limiter.exempt
def get_categories_api():
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        # Берем все, сортируем по позиции
        rows = conn.execute("SELECT * FROM categories ORDER BY position ASC").fetchall()

        cats = [dict(r) for r in rows]
        return jsonify({"success": True, "categories": cats})


# === API: СОХРАНИТЬ КАТЕГОРИЮ ===
@app.route('/api/admin/category/save', methods=['POST'])
@role_required('manager', 'superadmin')
def save_category_api():
    data = request.json

    cat_id = data.get('id')
    slug = data.get('slug')
    parent = data.get('parent_slug') or None
    ru = data.get('title_ru')
    ua = data.get('title_ua')
    image_url = data.get('image_url', '')

    # Достаем новые поля SEO
    seo_title_ru = data.get('seo_title_ru', '')
    seo_desc_ru = data.get('seo_description_ru', '')
    seo_title_ua = data.get('seo_title_ua', '')
    seo_desc_ua = data.get('seo_description_ua', '')

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        if cat_id:
            cursor.execute("""
                UPDATE categories 
                SET slug=?, parent_slug=?, title_ru=?, title_ua=?, image_url=?,
                    seo_title_ru=?, seo_description_ru=?, seo_title_ua=?, seo_description_ua=?
                WHERE id=?
            """, (slug, parent, ru, ua, image_url, seo_title_ru, seo_desc_ru, seo_title_ua, seo_desc_ua, cat_id))
        else:
            cursor.execute("SELECT MAX(position) FROM categories WHERE parent_slug IS ?", (parent,))
            res = cursor.fetchone()
            pos = (res[0] + 1) if (res and res[0] is not None) else 0
            cursor.execute("""
                INSERT INTO categories (slug, parent_slug, title_ru, title_ua, image_url, position, seo_title_ru, seo_description_ru, seo_title_ua, seo_description_ua) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (slug, parent, ru, ua, image_url, pos, seo_title_ru, seo_desc_ru, seo_title_ua, seo_desc_ua))
        conn.commit()
    return jsonify({"success": True})


# === API: УДАЛИТЬ КАТЕГОРИЮ ===
@app.route('/api/admin/category/delete', methods=['POST'])
@role_required('manager', 'superadmin')
def delete_category_api():
    data = request.json
    cat_id = data.get('id')

    with sqlite3.connect(DB_NAME) as conn:
        # Удаляем категорию. (В идеале надо проверять, есть ли в ней товары, но пока просто удалим)
        conn.execute("DELETE FROM categories WHERE id=?", (cat_id,))
        conn.commit()
    return jsonify({"success": True})


# === API: СОРТИРОВКА КАТЕГОРИЙ ===
@app.route('/api/admin/category/reorder', methods=['POST'])
@role_required('manager', 'superadmin')
def reorder_categories_api():
    ids = request.json.get('ids', [])

    with sqlite3.connect(DB_NAME) as conn:
        for idx, cid in enumerate(ids):
            conn.execute("UPDATE categories SET position=? WHERE id=?", (idx, cid))
        conn.commit()
    return jsonify({"success": True})


# === API: ПОИСК ТОВАРОВ (ПУБЛИЧНЫЙ) ===
@app.route('/api/search', methods=['GET'])
def public_search_api():
    query = request.args.get('q', '').strip()

    if len(query) < 2:
        return jsonify({"success": True, "results": []})

    # 1. Оригинальный запрос (например "gfzkmybr" или "Паяльник")
    term_orig = f"%{query.lower()}%"

    # 2. Исправленный запрос (например "паяльник")
    fixed_query = fix_layout(query)
    term_fixed = f"%{fixed_query.lower()}%"

    with sqlite3.connect(DB_NAME) as conn:
        # Учим SQLite понимать нижний регистр для кириллицы
        conn.create_function("LOWER", 1, lambda s: s.lower() if s else s)

        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # SQL: Ищем совпадение ИЛИ по оригиналу, ИЛИ по исправленной раскладке
        sql = """
            SELECT * FROM products 
            WHERE (
                LOWER(title_ru) LIKE ? OR 
                LOWER(title_ua) LIKE ? OR 
                LOWER(sku) LIKE ? OR

                LOWER(title_ru) LIKE ? OR 
                LOWER(title_ua) LIKE ? 
            )
            AND is_visible = 1 
            AND deleted_at IS NULL
            ORDER BY in_stock DESC, price DESC
        """

        # Передаем параметры: 3 раза оригинал, 2 раза исправленный (для названий)
        cursor.execute(sql, (term_orig, term_orig, term_orig, term_fixed, term_fixed))
        rows = cursor.fetchall()

        results = []
        for row in rows:
            p = dict(row)
            try:
                p['images'] = json.loads(row['images_json'])
                p['image'] = p['images'][0] if p['images'] else ''
            except:
                p['images'] = []
                p['image'] = ''

            results.append(p)

    return jsonify({"success": True, "results": results})


# === СТРАНИЦА БАННЕРОВ ===
@app.route('/admin/<lang>/banners')
@role_required('manager', 'superadmin')
def admin_banners_page(lang):
    if lang not in ['ru', 'ua']: return redirect('/admin/ru/banners')
    try:
        # Мы создадим этот файл на Шаге 2
        with open(f'admin/{lang}/banners.html', 'r', encoding='utf-8') as f:
            return render_template_string(f.read())
    except FileNotFoundError:
        return f"Error: File admin/{lang}/banners.html not found!"


# === API: СПИСОК БАННЕРОВ (АДМИН) ===
@app.route('/api/admin/banners', methods=['GET'])
@role_required('manager', 'superadmin')
def admin_get_banners():
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        # Сортируем по позиции
        rows = conn.execute("SELECT * FROM banners ORDER BY position ASC").fetchall()
        banners = [dict(r) for r in rows]
    return jsonify({"success": True, "banners": banners})


# === API: ЗАГРУЗКА БАННЕРА ===
@app.route('/api/admin/banner/upload', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_upload_banner():
    if 'file' not in request.files: return jsonify({"success": False, "error": "No file"})
    file = request.files['file']
    # ПРИНИМАЕМ ТИП УСТРОЙСТВА И СТИЛЬ
    device_type = request.form.get('device_type', 'pc')
    css_style = request.form.get('css_style', '')
    target_lang = request.form.get('target_lang', 'all')

    if file.filename == '': return jsonify({"success": False, "error": "Empty filename"})

    ALLOWED_BANNERS = {'png', 'jpg', 'jpeg', 'webp', 'mp4', 'webm'}
    ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else ''

    if ext not in ALLOWED_BANNERS:
        return jsonify({"success": False, "error": "Invalid file type"})

    file_type = 'video' if ext in ['mp4', 'webm'] else 'image'
    BANNER_FOLDER = 'assets/banners'
    if not os.path.exists(BANNER_FOLDER): os.makedirs(BANNER_FOLDER)

    filename = secure_filename(file.filename)
    ts = int(datetime.now().timestamp())
    filename = f"{ts}_{filename}"

    file.save(os.path.join(BANNER_FOLDER, filename))
    web_path = f"/assets/banners/{filename}"

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT MAX(position) FROM banners")
        res = cursor.fetchone()
        pos = (res[0] + 1) if (res and res[0] is not None) else 0

        # Сохраняем css_style и target_lang
        cursor.execute(
            "INSERT INTO banners (filename, file_type, position, is_visible, created_at, css_style, device_type, target_lang) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (web_path, 'video' if filename.endswith(('mp4', 'webm')) else 'image', pos, 1, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), css_style, device_type, target_lang))
        conn.commit()

    return jsonify({"success": True})

@app.route('/api/admin/banner/update_style', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_banner_update_style():
    data = request.json
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("""
                    UPDATE banners 
                    SET css_style = ?, device_type = ?, target_lang = ? 
                    WHERE id = ?
                """, (data['css_style'], data.get('device_type', 'pc'), data.get('target_lang', 'all'), data['id']))
        conn.commit()
    return jsonify({"success": True})

# === API: УДАЛЕНИЕ БАННЕРА ===
@app.route('/api/admin/banner/delete', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_delete_banner():
    data = request.json
    bid = data.get('id')

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        # Сначала получаем имя файла, чтобы удалить с диска
        cursor.execute("SELECT filename FROM banners WHERE id=?", (bid,))
        row = cursor.fetchone()
        if row:
            # Путь в базе начинается с /, убираем его для os.remove
            file_path = row[0].lstrip('/')
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except:
                    pass

            cursor.execute("DELETE FROM banners WHERE id=?", (bid,))
            conn.commit()

    return jsonify({"success": True})

# === API: ВИДИМОСТЬ БАННЕРА ===
@app.route('/api/admin/banner/visibility', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_banner_visibility():
    data = request.json
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("UPDATE banners SET is_visible = ? WHERE id = ?", (data['is_visible'], data['id']))
        conn.commit()
    return jsonify({"success": True})


# === API: СОРТИРОВКА БАННЕРОВ ===
@app.route('/api/admin/banner/reorder', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_banner_reorder():
    ids = request.json.get('ids', [])
    with sqlite3.connect(DB_NAME) as conn:
        for idx, bid in enumerate(ids):
            conn.execute("UPDATE banners SET position = ? WHERE id = ?", (idx, bid))
        conn.commit()
    return jsonify({"success": True})


# === ПУБЛИЧНЫЙ API ДЛЯ ГЛАВНОЙ СТРАНИЦЫ ===
@app.route('/api/banners', methods=['GET'])
def public_get_banners():
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        # ДОБАВИЛИ device_type и target_lang В SELECT
        rows = conn.execute("""
                    SELECT filename, file_type, css_style, device_type, target_lang 
                    FROM banners 
                    WHERE is_visible = 1 
                    ORDER BY position ASC
                """).fetchall()
        banners = [dict(r) for r in rows]
    return jsonify({"success": True, "banners": banners})

# === API: ОТЗЫВЫ (ПУБЛИЧНЫЕ) ===
@app.route('/api/reviews', methods=['GET'])
@limiter.limit("5 per hour") # Не больше 5 отзывов в час с одного IP
def get_public_reviews():
    # Получаем список видимых отзывов
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reviews WHERE is_visible = 1 ORDER BY id DESC")
        rows = cursor.fetchall()
        reviews = [dict(r) for r in rows]
    return jsonify({"success": True, "reviews": reviews})

@app.route('/api/reviews/count', methods=['GET'])
def get_reviews_count():
    # Легкий запрос только для шапки (число)
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT count(*) FROM reviews WHERE is_visible = 1")
        count = cursor.fetchone()[0]
    return jsonify({"success": True, "count": count})

@app.route('/api/reviews/add', methods=['POST'])
def add_public_review():
    data = request.json
    author = data.get('author')
    rating = int(data.get('rating', 5))
    comment = data.get('comment')
    # Формируем дату как DD.MM.YYYY
    date_str = datetime.now().strftime("%d.%m.%Y %H:%M")

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
                    INSERT INTO reviews (product_id, author, rating, comment, date, is_visible) 
                    VALUES (0, ?, ?, ?, ?, 1) 
                """, (author, rating, comment, date_str))
        conn.commit()
    return jsonify({"success": True})


# === API: ОТЗЫВЫ (АДМИН) ===
@app.route('/api/admin/reviews', methods=['GET'])
@role_required('manager', 'superadmin')
def admin_get_reviews():
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reviews ORDER BY id DESC")
        rows = cursor.fetchall()
        reviews = [dict(r) for r in rows]
    return jsonify({"success": True, "reviews": reviews})

@app.route('/api/admin/review/delete', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_delete_review():
    data = request.json
    with sqlite3.connect(DB_NAME) as conn:
        # Полное удаление (или можно делать is_visible=0)
        conn.execute("DELETE FROM reviews WHERE id = ?", (data['id'],))
        conn.commit()
    return jsonify({"success": True})

@app.route('/api/admin/review/reply', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_reply_review():
    data = request.json
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("UPDATE reviews SET reply = ? WHERE id = ?", (data['reply'], data['id']))
        conn.commit()
    return jsonify({"success": True})

@app.route('/admin/ru/reviews')
@role_required('manager', 'superadmin')
def admin_reviews_page():
    # Отдаем файл reviews.html из папки admin/ru
    return send_from_directory('admin/ru', 'reviews.html')

@app.route('/api/admin/review/visibility', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_review_vis():
    data = request.json
    try:
        with sqlite3.connect(DB_NAME) as conn:
            # Обновляем статус is_visible
            conn.execute("UPDATE reviews SET is_visible = ? WHERE id = ?", (data['is_visible'], data['id']))
            conn.commit()
        return jsonify({"success": True})
    except Exception as e:
        print(f"Error in visibility: {e}")
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/admin/reviews/count_all', methods=['GET'])
@role_required('manager', 'superadmin')
def admin_reviews_count_all():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        # Считаем ВСЕ отзывы (и видимые, и скрытые)
        cursor.execute("SELECT count(*) FROM reviews")
        count = cursor.fetchone()[0]
    return jsonify({"success": True, "count": count})

@app.route('/admin/ua/reviews')
@role_required('manager', 'superadmin')
def admin_reviews_page_ua():
    return send_from_directory('admin/ua', 'reviews.html')


# Функция для получения настройки из БД
def get_setting(key_name):
    try:
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM settings WHERE key = ?", (key_name,))
            row = cursor.fetchone()
            return row[0] if row else None
    except Exception as e:
        print(f"Ошибка чтения настройки {key_name}: {e}")
        return None


def send_to_keepincrm(order_id, crm_data, items, total_sum):
    api_token = get_setting('crm_api_key')
    if api_token:
        api_token = api_token.strip()

    if not api_token:
        print("⚠️ Ошибка: API ключ не найден!")
        return None

    headers = {
        'X-Auth-Token': api_token,
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }

    site_url = get_setting('site_url') or "https://radio-box.com.ua"

    # --- 1. Нормализация данных покупателя ---
    raw_phone = str(crm_data.get('phone', '') or '').strip()
    user_email = str(crm_data.get('email', '') or '').strip()
    person_name = str(crm_data.get('name', '') or '').strip() or "Клієнт"

    digits = re.sub(r'\D', '', raw_phone)
    if len(digits) == 10 and digits.startswith('0'):
        formatted_phone = f"+38{digits}"
    elif len(digits) == 12 and digits.startswith('380'):
        formatted_phone = f"+{digits}"
    elif len(digits) >= 9:
        formatted_phone = f"+{digits}"
    else:
        formatted_phone = raw_phone

    # --- 2. Поиск клиента строго по последним 9 цифрам телефона ---
    client_id = None
    search_digits = digits[-9:] if len(digits) >= 9 else ""

    if search_digits:
        try:
            r_find = requests.get(
                "https://api.keepincrm.com/v1/clients",
                headers=headers,
                params={"query": search_digits, "per_page": 10},
                timeout=5
            )
            if r_find.status_code == 200:
                for c in r_find.json().get('items', []):
                    client_phones = [re.sub(r'\D', '', p) for p in c.get('phones', [])]
                    if any(p.endswith(search_digits) for p in client_phones if len(p) >= 9):
                        client_id = c['id']
                        break
        except Exception as e:
            print(f"⚠️ Ошибка поиска клиента по телефону: {e}")

    # Проверяем динамически по базе: не принадлежит ли эта почта сотруднику/админу
    is_staff_email = False
    if user_email:
        try:
            with sqlite3.connect(DB_NAME) as conn:
                cur = conn.cursor()
                cur.execute("SELECT id FROM users WHERE email = ? AND role IN ('manager', 'superadmin')",
                            (user_email,))
                if cur.fetchone():
                    is_staff_email = True
        except Exception as e:
            print(f"⚠️ Ошибка проверки роли email: {e}")

    # Ищем в CRM по email только реальных клиентов, а не сотрудников
    if not client_id and user_email and not is_staff_email:
        try:
            r_find_email = requests.get(
                "https://api.keepincrm.com/v1/clients",
                headers=headers,
                params={"query": user_email, "per_page": 10},
                timeout=5
            )
            if r_find_email.status_code == 200:
                for c in r_find_email.json().get('items', []):
                    if c.get('email', '').strip().lower() == user_email.lower():
                        client_id = c['id']
                        break
        except Exception as e:
            print(f"⚠️ Ошибка поиска по email: {e}")

    # --- 3. Полное обновление карточки клиента (Название + Контактное лицо) ---
    if client_id:
        try:
            update_payload = {
                "title": person_name,
                "person": person_name,
                "name": person_name,
                "company_name": person_name,
                "phones": [formatted_phone] if len(digits) >= 9 else []
            }
            if user_email:
                update_payload["email"] = user_email

            r_upd = requests.put(
                f"https://api.keepincrm.com/v1/clients/{client_id}",
                headers=headers,
                json=update_payload,
                timeout=5
            )
            print(f"[*] Обновление карточки клиента {client_id} (статус {r_upd.status_code}) -> {person_name}")
        except Exception as e:
            print(f"⚠️ Ошибка обновления карточки клиента: {e}")

    # --- 4. Формирование списка товаров ---
    products_list = []
    for item in items:
        p_title = item.get('title') or 'Товар'
        p_sku = str(item.get('sku') or '').strip()
        raw_image = item.get('image') or ''

        if raw_image.startswith('http'):
            image_url = raw_image
        elif raw_image:
            image_url = f"{site_url.rstrip('/')}/{raw_image.lstrip('/')}"
        else:
            image_url = ""

        products_list.append({
            'amount': int(item.get('qty', 1)),
            'title': p_title,
            'product_attributes': {
                'sku': p_sku,
                'title': p_title,
                'price': float(item.get('price', 0)),
                'currency': 'UAH',
                'image_url': image_url
            }
        })

    # --- 5. Формирование сделки ---

    payload = {
        'title': str(order_id),
        'source_id': 7,
        'status_id': 5,
        'main_responsible_id': 1,
        'delivery': {
            'city': crm_data.get('city'),
            'point': crm_data.get('point'),
            'city_ref': crm_data.get('city_ref'),
            'point_ref': crm_data.get('point_ref')
        },
        'comment': crm_data.get('comment', ''),
        'custom_fields': [
            {'name': 'sluzhba_dostavki_335', 'value': crm_data.get('delivery')},
            {'name': 'oplata_334', 'value': crm_data.get('payment')},
            {'name': 'misto_dostavki_338', 'value': crm_data.get('city')},
            {'name': 'viddiliennia_339', 'value': crm_data.get('point')},
            {'name': 'utm_source_353', 'value': crm_data.get('utm_source', '')},
            {'name': 'gclid_354', 'value': crm_data.get('gclid', '')},
            {'name': 'status_oplati_356', 'value': 'Не сплачено'}
        ],
        'jobs_attributes': products_list
    }

    if client_id:
        payload['client_id'] = client_id
    else:
        valid_phones = [formatted_phone] if len(digits) >= 9 else []
        payload['client_attributes'] = {
            'title': person_name,
            'person': person_name,
            'name': person_name,
            'email': user_email,
            'phones': valid_phones,
            'lead': True
        }

    url = 'https://api.keepincrm.com/v1/agreements'
    timeouts = ((5, 25), (5, 35))  # (connect_timeout, read_timeout) на попытку

    for attempt, req_timeout in enumerate(timeouts, start=1):
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=req_timeout)
            if r.status_code in [200, 201]:
                crm_id = r.json().get('id')
                print(f"✅ Успех! Сделка #{order_id} создана в KeepinCRM (CRM ID: {crm_id}) на имя '{person_name}'")
                return crm_id
            print(f"❌ Ошибка KeepinCRM ({r.status_code}): {r.text}")
            return None
        except requests.exceptions.Timeout as e:
            print(f"⏳ Таймаут KeepinCRM (попытка {attempt}/{len(timeouts)}, timeout={req_timeout}): {e}")
            if attempt < len(timeouts):
                time.sleep(2)
        except Exception as e:
            print(f"❌ Критическая ошибка: {e}")
            return None

    print(f"❌ Не удалось создать сделку #{order_id} в KeepinCRM после {len(timeouts)} попыток")
    return None

@app.route('/api/admin/import_prom', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_import_prom():
    if 'file' not in request.files:
        return jsonify({"success": False, "error": "Нет файла"})

    file = request.files['file']
    if not file:
        return jsonify({"success": False, "error": "Пустой файл"})

    try:
        # Читаем CSV (Prom.ua обычно в кодировке utf-8 или cp1251)
        # Попробуем прочитать как текст
        stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
        csv_input = csv.DictReader(stream)

        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()

            count = 0
            for row in csv_input:
                # Маппинг полей из CSV Прома
                # Названия колонок должны совпадать с твоим файлом!
                # Проверь первую строку CSV файла.

                code = row.get('Код_товару') or row.get('Идентификатор_товару')
                title = row.get('Назва_позиції')
                price = row.get('Ціна')
                desc = row.get('Опис')  # Тут HTML
                image = row.get('Посилання_зображення')
                cat_name = row.get('Назва_групи')
                qty_str = row.get('Кількість', '0')
                brand = row.get('Виробник') or row.get('Бренд') or row.get('Производитель') or ""

                # Очистка цены (убрать пробелы)
                try:
                    price = float(price.replace(' ', '').replace(',', '.'))
                except:
                    price = 0

                # Очистка количества
                try:
                    qty = int(float(qty_str.replace(' ', '').replace(',', '.')))
                except:
                    qty = 0

                # Генерируем slug (id)
                pid = f"p_{random.randint(10000, 99999)}"
                if code: pid = code  # Если есть артикул, используем его как ID

                # Простейшая обработка категорий (сохраняем строку,
                # в идеале нужно создавать категорию в таблице categories)
                category = "general"
                # Можно дописать логику поиска category_id по названию cat_name

                # Вставляем или Обновляем (UPSERT)
                # Если товар с таким ID (code) уже есть -> обновим цену и остаток
                cursor.execute("SELECT id FROM products WHERE id = ?", (pid,))
                exists = cursor.fetchone()

                if exists:
                    cursor.execute("""
                        UPDATE products SET 
                        price=?, quantity=?, title_ru=?, description_ru=?, image=?, brand=?
                        WHERE id=?
                    """, (price, qty, title, desc, image, brand, pid))
                else:
                    cursor.execute("""
                        INSERT INTO products (id, category, title_ru, price, image, description_ru, quantity, date, brand)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (pid, category, title, price, image, desc, qty, datetime.now(), brand))

                count += 1

            conn.commit()

        return jsonify({"success": True, "message": f"Обработано {count} товаров"})

    except Exception as e:
        print(f"Import Error: {e}")
        return jsonify({"success": False, "error": str(e)})


# Не забудь, что в начале файла должно быть: import openpyxl

# Простая функция транслитерации для создания slug (ссылок)
def simple_slugify(text):
    if not text: return ""
    # Словарь замен
    translit = {
        'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'yo', 'ж': 'zh',
        'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o',
        'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'kh', 'ц': 'ts',
        'ч': 'ch', 'ш': 'sh', 'щ': 'sch', 'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu',
        'я': 'ya', 'і': 'i', 'ї': 'yi', 'є': 'ye', 'ґ': 'g', ' ': '-', '/': '-', '\\': '-'
    }
    text = text.lower()
    res = []
    for char in text:
        if char in translit:
            res.append(translit[char])
        elif char.isalnum() or char == '-':
            res.append(char)
    # Убираем лишние дефисы
    return re.sub(r'-+', '-', "".join(res)).strip('-')


@app.route('/api/admin/import_keepincrm_xlsx', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_import_keepincrm_xlsx():
    if 'file' not in request.files: return jsonify({"success": False, "error": "Нет файла"})

    file = request.files['file']
    if not file: return jsonify({"success": False, "error": "Пустой файл"})

    try:
        wb = openpyxl.load_workbook(file, data_only=True)

        # Поиск листов
        sheet_products = None
        sheet_groups = None

        for name in wb.sheetnames:
            lower = name.lower()
            if any(x in lower for x in ["products", "товар", "export products"]):
                sheet_products = wb[name]
            if any(x in lower for x in ["groups", "груп", "export groups"]):
                sheet_groups = wb[name]

        if not sheet_products and len(wb.sheetnames) > 0: sheet_products = wb.worksheets[0]
        if not sheet_groups and len(wb.sheetnames) > 1: sheet_groups = wb.worksheets[1]

        if not sheet_products:
            return jsonify({"success": False, "error": "Не найден лист с товарами"})

        # === 1. ГРУППЫ ===
        crm_group_map = {}
        if sheet_groups:
            rows_g = list(sheet_groups.iter_rows(values_only=True))
            if rows_g and len(rows_g) > 0:
                # replace('\ufeff', '') убирает невидимые символы в начале
                headers_g = {str(h).replace('\ufeff', '').strip().lower(): i for i, h in enumerate(rows_g[0]) if
                             h is not None}

                def get_g(row, names):
                    for n in names:
                        key = n.lower()
                        if key in headers_g: return row[headers_g[key]]
                    return None

                with sqlite3.connect(DB_NAME) as conn:
                    cursor = conn.cursor()
                    for row in rows_g[1:]:
                        ext_id = get_g(row, ['Номер_групи', 'Номер_группы', 'GroupId', 'ID'])
                        if not ext_id: continue
                        ext_id = str(ext_id).strip()

                        title = get_g(row, ['Назва_групи', 'Название_группы', 'GroupName', 'Name'])
                        title = str(title).strip() if title else "Без названия"

                        title_ua = get_g(row, ['Назва_групи_укр', 'Название_группы_укр'])
                        title_ua = str(title_ua).strip() if title_ua else title

                        parent_ext_id = get_g(row, ['Номер_батьківської_групи', 'ParentId'])
                        parent_ext_id = str(parent_ext_id).strip() if parent_ext_id else None

                        slug = get_g(row, ['Ідентифікатор_групи', 'Slug'])
                        if not slug:
                            slug = simple_slugify(title)
                        else:
                            slug = str(slug).strip()

                        crm_group_map[ext_id] = slug

                        cursor.execute("SELECT id FROM categories WHERE slug = ?", (slug,))
                        if cursor.fetchone():
                            cursor.execute("UPDATE categories SET title_ru=?, title_ua=? WHERE slug=?",
                                           (title, title_ua, slug))
                        else:
                            parent_slug = crm_group_map.get(parent_ext_id)
                            cursor.execute(
                                "INSERT INTO categories (slug, parent_slug, title_ru, title_ua, position) VALUES (?, ?, ?, ?, 0)",
                                (slug, parent_slug, title, title_ua))
                    conn.commit()

        # === 2. ТОВАРЫ ===
        rows_p = list(sheet_products.iter_rows(values_only=True))
        if not rows_p: return jsonify({"success": False, "error": "Лист пуст"})

        # Чистим заголовки от мусора
        headers_p = {str(h).replace('\ufeff', '').strip().lower(): i for i, h in enumerate(rows_p[0]) if h is not None}

        def get_p(row, names):
            for n in names:
                key = n.lower().strip()
                if key in headers_p:
                    val = row[headers_p[key]]
                    if val is not None: return val
            return None

        updated_count = 0
        created_count = 0

        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()

            for idx, row in enumerate(rows_p[1:]):
                sku = get_p(row, ['Код_товару', 'Код товара', 'Артикул', 'Article', 'sku'])
                if not sku: continue
                sku = str(sku).strip()

                # Названия
                title_ru = str(get_p(row, ['Назва_позиції', 'Название_позиции', 'Title']) or "")
                title_ua = str(get_p(row, ['Назва_позиції_укр', 'Название_позиции_укр', 'Title_ua']) or title_ru)

                # Описания
                desc_ru = str(get_p(row, ['Опис', 'Описание', 'Description']) or "")
                desc_ua = str(get_p(row, ['Опис_укр', 'Описание_укр', 'Description_ua']) or desc_ru)

                # 1. Считываем "сырые" данные из файла (ищем по всем возможным названиям)
                raw_seo_t_ru = str(get_p(row, ['HTML_заголовок', 'SEO Title', 'html_заголовок']) or "").strip()
                raw_seo_t_ua = str(
                    get_p(row, ['HTML_заголовок_укр', 'SEO Title UA', 'html_заголовок_укр']) or "").strip()

                raw_seo_d_ru = str(get_p(row, ['HTML_описание', 'SEO Description', 'html_описание']) or "").strip()
                raw_seo_d_ua = str(
                    get_p(row, ['HTML_описание_укр', 'SEO Description UA', 'html_описание_укр']) or "").strip()

                # 2. ПЕРЕКРЕСТНОЕ ЗАПОЛНЕНИЕ (Если одно пустое, берем у соседа)
                # Пример: Если нет RU заголовка, но есть UA -> копируем UA в RU
                if not raw_seo_t_ru and raw_seo_t_ua:
                    raw_seo_t_ru = raw_seo_t_ua
                if not raw_seo_t_ua and raw_seo_t_ru:
                    raw_seo_t_ua = raw_seo_t_ru

                # То же самое для описания
                if not raw_seo_d_ru and raw_seo_d_ua:
                    raw_seo_d_ru = raw_seo_d_ua
                if not raw_seo_d_ua and raw_seo_d_ru:
                    raw_seo_d_ua = raw_seo_d_ru

                # 3. ФИНАЛЬНАЯ ПОДСТРАХОВКА (Если всё равно пусто — берем название товара)
                # Заполняем переменную seo_title (для базы)
                if raw_seo_t_ru:
                    seo_title = raw_seo_t_ru
                else:
                    seo_title = title_ru  # Совсем пусто -> берем имя товара

                # Заполняем переменную seo_title_ua (для базы)
                if raw_seo_t_ua:
                    seo_title_ua = raw_seo_t_ua
                else:
                    # Если есть укр название - берем его, если нет - ру название
                    seo_title_ua = title_ua if title_ua else title_ru

                # Описания просто присваиваем (тут названием товара заменять не надо)
                seo_desc = raw_seo_d_ru
                seo_desc_ua = raw_seo_d_ua

                # Цена и кол-во
                try:
                    price = float(str(get_p(row, ['Ціна', 'Цена', 'Price'])).replace(',', '.').replace(' ', ''))
                except:
                    price = 0.0

                try:
                    qty = int(float(
                        str(get_p(row, ['Кількість', 'Количество', 'Залишок', 'Остаток'])).replace(',', '.').replace(
                            ' ', '')))
                except:
                    qty = 0

                stock_status = str(get_p(row, ['Наявність', 'Наличие', 'Stock']) or "").lower()
                is_available = stock_status in ['+', '!', 'true', 'yes', 'есть', 'в наличии']
                in_stock = 1 if (qty > 0 or is_available) else 0

                # Единицы
                unit_raw = str(get_p(row, ['Одиниця_виміру', 'Единица измерения', 'Unit']) or "").lower()
                unit_type = 'set' if any(x in unit_raw for x in ['комплект', 'набір', 'set']) else 'pcs'

                # Категория
                cat_slug = "general"
                group_id = str(get_p(row, ['Номер_групи', 'Номер_группы', 'GroupId']) or "").strip()
                if group_id in crm_group_map:
                    cat_slug = crm_group_map[group_id]

                brand = str(get_p(row, ['Бренд', 'Виробник', 'Производитель', 'Brand']) or "").strip()

                # Картинки
                image_url = get_p(row, ['Посилання_зображення', 'Ссылка_изображения', 'Ссылка_на_изображение', 'Image'])
                images = []
                if image_url:
                    images = [p.strip() for p in str(image_url).replace(';', ',').split(',') if p.strip()]
                images_json = json.dumps(images)

                cursor.execute("SELECT id FROM products WHERE sku = ?", (sku,))
                if cursor.fetchone():
                    cursor.execute("""
                        UPDATE products SET 
                        title_ru=?, title_ua=?, description_ru=?, description_ua=?,
                        price=?, quantity=?, qty_stock=?, in_stock=?, images_json=?, category=?,
                        unit_type=?, 
                        seo_title=?, seo_description=?,
                        seo_title_ua=?, seo_description_ua=?, brand=?
                        WHERE sku=?
                    """, (
                    title_ru, title_ua, desc_ru, desc_ua, price, qty, qty, in_stock, images_json, cat_slug, unit_type,
                    seo_title, seo_desc, seo_title_ua, seo_desc_ua, brand, sku))
                    updated_count += 1
                else:
                    cursor.execute("""
                        INSERT INTO products (
                            sku, title_ru, title_ua, description_ru, description_ua, 
                            price, quantity, qty_stock, in_stock, images_json, 
                            category, unit_type, created_at, on_index, is_visible,
                            seo_title, seo_description, seo_title_ua, seo_description_ua, brand
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 1, ?, ?, ?, ?, ?)
                    """, (sku, title_ru, title_ua, desc_ru, desc_ua, price, qty, qty, in_stock, images_json, cat_slug,
                          unit_type, datetime.now(),
                          seo_title, seo_desc, seo_title_ua, seo_desc_ua, brand))
                    created_count += 1

            conn.commit()

        return jsonify(
            {"success": True, "message": f"Импорт завершен!\nОбновлено: {updated_count}\nСоздано: {created_count}"})

    except Exception as e:
        return jsonify({"success": False, "error": f"Ошибка: {str(e)}"})


# === СПЕЦИАЛЬНАЯ КОМАНДА: УБРАТЬ ВСЁ С ВИТРИНЫ ===
@app.route('/api/admin/reset_vitrine')
@role_required('superadmin')
def reset_vitrine_all():
    with sqlite3.connect(DB_NAME) as conn:
        # Ставим 0 (выкл) для всех товаров
        conn.execute("UPDATE products SET on_index = 0")
        conn.commit()

    return "✅ Готово! Со всех товаров снята галочка 'На витрине'. Теперь добавь вручную только нужные."


def run_keepincrm_sync():
    """Общая функция синхронизации остатков и цен с KeepinCRM"""
    api_token = get_setting('crm_api_key')
    office_id = "40620"

    if not api_token:
        return {"success": False, "error": "API ключ не найден"}

    headers = {'X-Auth-Token': api_token.strip(), 'Accept': 'application/json'}

    updated_count = 0
    total_crm_items = 0
    page = 1

    try:
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()

            while True:
                url = f"https://api.keepincrm.com/v1/materials?per_page=50&page={page}&office_id={office_id}"
                r = requests.get(url, headers=headers, timeout=15)

                if r.status_code != 200:
                    break

                data = r.json()
                items = data.get('items') or []

                if not items:
                    break

                for item in items:
                    total_crm_items += 1
                    crm_sku = str(item.get('sku', '')).strip()
                    if not crm_sku:
                        continue

                    new_price = item.get('price_amount') or 0
                    new_stock = item.get('stock_available') or 0

                    crm_unit = str(item.get('unit', '')).lower().strip()
                    new_unit_type = 'set' if any(x in crm_unit for x in ['комплект', 'набір', 'set']) else 'pcs'

                    stock_status = 1 if float(new_stock) > 0 else 0

                    cursor.execute("""
                        UPDATE products 
                        SET price = ?, quantity = ?, qty_stock = ?, in_stock = ?, unit_type = ?
                        WHERE sku = ? OR sku = ?
                    """, (new_price, new_stock, new_stock, stock_status, new_unit_type, crm_sku, crm_sku.lstrip('0')))

                    if cursor.rowcount > 0:
                        updated_count += 1

                page += 1

            conn.commit()

        # Сбрасываем кэш каталога, чтобы свежие остатки сразу появились на сайте
        CATALOG_CACHE["data"] = None
        CATALOG_CACHE["updated_at"] = 0

        return {
            "success": True,
            "message": f"Синхронизация завершена!\nОбновлено: {updated_count}\nПроверено в CRM: {total_crm_items}"
        }

    except Exception as e:
        return {"success": False, "error": f"Ошибка: {str(e)}"}


@app.route('/api/admin/sync_keepincrm', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_sync_keepincrm():
    return jsonify(run_keepincrm_sync())


@app.route('/api/webhooks/keepincrm', methods=['POST'])
def keepincrm_webhook():
    data = request.json
    if not data:
        return jsonify({"success": False, "error": "No data"}), 400

    print(f"[*] Получен вебхук из CRM: {data}")

    # Проверка источника (игнорируем чужие заказы)
    incoming_source = str(data.get('source') or data.get('source_id') or "")
    if incoming_source not in ['7', '311362']:
        return jsonify({"success": True, "message": f"Ignored: source {incoming_source}"}), 200

    crm_id = data.get('deal_id') or data.get('id')
    order_id = data.get('order_id')
    incoming_products = data.get('products', [])

    # Обработка ТТН
    raw_ttn = data.get('ttn') or data.get('delivery_ttn')
    new_ttn = str(raw_ttn[0] if isinstance(raw_ttn, list) and raw_ttn else raw_ttn or "").strip()

    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.row_factory = sqlite3.Row  # Для удобного обращения к полям
            cursor = conn.cursor()

            # Поиск заказа в локальной БД
            if not order_id and crm_id:
                cursor.execute("SELECT id FROM orders WHERE crm_id = ?", (crm_id,))
                row = cursor.fetchone()
                if row: order_id = row['id']

            if not order_id:
                return jsonify({"success": False, "error": "Order ID not found"}), 404

            # --- 1. ЛОГИКА ТОВАРОВ И ИНВЕНТАРИЗАЦИИ ---
            cursor.execute("SELECT items_json FROM orders WHERE id = ?", (order_id,))
            order_row = cursor.fetchone()

            # В базе сайта товары обычно хранятся с ID и SKU
            old_items_list = json.loads(order_row['items_json']) if order_row and order_row['items_json'] else []

            # Создаем карту текущего заказа: {sku: {qty, id, price, title}}
            # Используем SKU как ключ, так как CRM присылает SKU
            local_items_map = {str(item.get('sku')): item for item in old_items_list if item.get('sku')}

            new_items_for_json = []
            processed_skus = set()

            for p in incoming_products:
                sku = str(p.get('sku', '')).strip()
                if not sku: continue

                new_qty = int(float(p.get('amount', 0)))
                # Ищем товар в старом составе заказа по SKU
                old_item_data = local_items_map.get(sku, {})
                old_qty = int(old_item_data.get('qty', 0))

                diff = new_qty - old_qty

                if diff != 0:
                    # Обновляем обе колонки остатков: quantity и qty_stock
                    cursor.execute("""
                        UPDATE products 
                        SET qty_stock = MAX(0, qty_stock - ?), 
                            quantity = MAX(0, quantity - ?),
                            in_stock = CASE WHEN (quantity - ?) <= 0 THEN 0 ELSE 1 END
                        WHERE sku = ?
                    """, (diff, diff, diff, sku))

                    # Логируем изменение в историю заказа
                    log_ru = f"Обновлено кол-во SKU {sku} (CRM): {old_qty} -> {new_qty}"
                    log_ua = f"Оновлено к-сть SKU {sku} (CRM): {old_qty} -> {new_qty}"
                    cursor.execute(
                        "INSERT INTO order_logs (order_id, message_ru, message_ua, created_at) VALUES (?, ?, ?, ?)",
                        (order_id, log_ru, log_ua, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

                # Формируем новый объект товара.
                # Если товара не было в заказе раньше, пытаемся подтянуть его ID и цену из таблицы products
                if not old_item_data:
                    cursor.execute("SELECT id, price, title_ru FROM products WHERE sku = ?", (sku,))
                    p_info = cursor.fetchone()
                    item_to_save = {
                        "id": p_info['id'] if p_info else 0,
                        "sku": sku,
                        "qty": new_qty,
                        "price": p_info['price'] if p_info else 0,
                        "title": p_info['title_ru'] if p_info else f"SKU: {sku}"
                    }
                else:
                    item_to_save = old_item_data.copy()
                    item_to_save['qty'] = new_qty

                new_items_for_json.append(item_to_save)
                processed_skus.add(sku)

            # Проверка удаленных товаров (были в заказе, но пропали в CRM)
            for sku, old_item in local_items_map.items():
                if sku not in processed_skus:
                    return_qty = int(old_item.get('qty', 0))
                    cursor.execute(
                        "UPDATE products SET qty_stock = qty_stock + ?, quantity = quantity + ?, in_stock = 1 WHERE sku = ?",
                        (return_qty, return_qty, sku))

                    log_msg = f"Товар SKU {sku} удален из заказа в CRM. Возвращено на склад: {return_qty}"
                    cursor.execute(
                        "INSERT INTO order_logs (order_id, message_ru, message_ua, created_at) VALUES (?, ?, ?, ?)",
                        (order_id, log_msg, log_msg, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

            # Сохраняем обновленный JSON и пересчитываем общую сумму заказа
            total_price = sum(float(i.get('price', 0)) * int(i.get('qty', 0)) for i in new_items_for_json)
            cursor.execute("UPDATE orders SET items_json = ?, total_price = ? WHERE id = ?",
                           (json.dumps(new_items_for_json), total_price, order_id))

            # --- 2. ЛОГИКА ТТН ---
            if new_ttn:
                cursor.execute("SELECT ttn FROM orders WHERE id = ?", (order_id,))
                db_ttn = cursor.fetchone()
                if db_ttn and str(db_ttn['ttn']) != new_ttn:
                    cursor.execute("UPDATE orders SET ttn = ? WHERE id = ?", (new_ttn, order_id))
                    cursor.execute(
                        "INSERT INTO order_logs (order_id, message_ru, message_ua, created_at) VALUES (?, ?, ?, ?)",
                        (order_id, f"Добавлен ТТН: {new_ttn}", f"Додано ТТН: {new_ttn}",
                         datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

            # --- 3. ЛОГИКА СТАТУСА ---
            status_text = data.get('new_status')
            if status_text:
                for sid, names in CRM_STAGE_MAP.items():  #
                    if names['ua'] == status_text or names['ru'] == status_text:
                        cursor.execute("SELECT status FROM orders WHERE id = ?", (order_id,))
                        curr_status = cursor.fetchone()
                        if curr_status and curr_status['status'] != names['ru']:
                            cursor.execute("UPDATE orders SET status = ?, status_ua = ? WHERE id = ?",
                                           (names['ru'], names['ua'], order_id))
                            cursor.execute(
                                "INSERT INTO order_logs (order_id, message_ru, message_ua, created_at) VALUES (?, ?, ?, ?)",
                                (order_id, f"Статус: {names['ru']}", f"Статус: {names['ua']}",
                                 datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

                            if sid == 7:  # Оплачено
                                cursor.execute("UPDATE orders SET payment_status = 'Оплачено' WHERE id = ?",
                                               (order_id,))
                        break

            conn.commit()
            return jsonify({"success": True}), 200

    except Exception as e:
        print(f"[-] Ошибка вебхука: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/admin/order/update_item', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_update_order_item():
    data = request.json
    order_id = data.get('order_id')
    product_id = int(data.get('product_id'))
    new_qty = int(data.get('qty'))

    if new_qty < 1:
        return jsonify({"success": False, "error": "Количество не может быть меньше 1"})

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # 1. Получаем текущие данные заказа
        cursor.execute("SELECT items_json, total_price FROM orders WHERE id=?", (order_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"success": False, "error": "Order not found"})

        items = json.loads(row['items_json'])
        total_price = 0
        old_qty = 0
        product_title = ""
        found = False

        # 2. Обновляем количество у конкретного товара и считаем новую сумму
        for item in items:
            if int(item.get('id')) == product_id:
                old_qty = int(item.get('qty', 0))
                item['qty'] = new_qty
                product_title = item.get('title', 'Товар')
                found = True
            total_price += float(item.get('price', 0)) * int(item.get('qty', 0))

        if not found:
            return jsonify({"success": False, "error": "Product not found in order"})

        # 3. Сохраняем обновленный заказ
        cursor.execute("UPDATE orders SET items_json=?, total_price=? WHERE id=?",
                       (json.dumps(items), total_price, order_id))

        # 4. Логируем изменение для профиля клиента
        log_ru = f"Изменено кол-во '{product_title}': {old_qty} -> {new_qty}"
        log_ua = f"Змінено к-сть '{product_title}': {old_qty} -> {new_qty}"
        cursor.execute("INSERT INTO order_logs (order_id, message_ru, message_ua, created_at) VALUES (?, ?, ?, ?)",
                       (order_id, log_ru, log_ua, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

        # 5. (Опционально) Корректируем остаток на складе
        diff = new_qty - old_qty
        if diff != 0:
            cursor.execute("UPDATE products SET qty_stock = qty_stock - ?, quantity = quantity - ? WHERE id = ?",
                           (diff, diff, product_id))

        conn.commit()
    return jsonify({"success": True})

@app.route('/api/liqpay/generate', methods=['POST'])
def liqpay_generate():
    data_req = request.json
    order_id = data_req.get('order_id')

    # Пробуем достать ключи по имени из init_db или по ID из settings.html
    LIQPAY_PUBLIC_KEY = get_setting('privatbank_merchant_id') or get_setting('pb_id')
    LIQPAY_PRIVATE_KEY = get_setting('privatbank_password') or get_setting('pb_pass')

    if not LIQPAY_PUBLIC_KEY or not LIQPAY_PRIVATE_KEY:
        return jsonify({"success": False, "error": "Ключи LiqPay не настроены в базе данных"})

    try:
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT total_price FROM orders WHERE id = ?", (order_id,))
            row = cursor.fetchone()

        if not row:
            return jsonify({"success": False, "error": "Заказ не найден"})

        total_price = row[0]

        # 1. Формируем JSON с параметрами платежа
        liqpay_params = {
            "public_key": LIQPAY_PUBLIC_KEY,
            "version": 3,
            "action": "pay",
            "amount": float(total_price),
            "currency": "UAH",
            "description": f"Оплата заказа №{order_id}",
            "order_id": str(order_id),
            "language": "ru",
            "server_url": "https://radio-box.com.ua/api/liqpay/callback"
        }

        # Выводим в консоль сервера для проверки (поможет понять, есть ли ключ)
        print("LIQPAY PARAMS TO ENCODE:", json.dumps(liqpay_params))

        # 2. Кодируем параметры в base64
        json_bytes = json.dumps(liqpay_params).encode('utf-8')
        data_str = base64.b64encode(json_bytes).decode('utf-8')

        # 3. Создаем подпись (signature)
        sign_str = LIQPAY_PRIVATE_KEY + data_str + LIQPAY_PRIVATE_KEY
        signature = base64.b64encode(hashlib.sha1(sign_str.encode('utf-8')).digest()).decode('utf-8')

        return jsonify({"success": True, "data": data_str, "signature": signature})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/liqpay/callback', methods=['POST'])
def liqpay_callback():
    # 1. Получаем зашифрованные данные и подпись от серверов LiqPay
    incoming_data = request.form.get('data')
    incoming_signature = request.form.get('signature')

    if not incoming_data or not incoming_signature:
        print("[-] Критично: Callback от LiqPay не содержит data или signature")
        return "Missing data or signature", 400

    # 2. Получаем секретный приватный ключ из настроек базы данных
    LIQPAY_PRIVATE_KEY = get_setting('privatbank_password') or get_setting('pb_pass')
    if not LIQPAY_PRIVATE_KEY:
        print("[-] Критично: Приватный ключ LiqPay не найден в настройках БД")
        return "Server configuration error", 500

    # 3. Валидация подписи (Проверяем, что запрос пришел именно от LiqPay)
    # Формула LiqPay: base64(sha1(private_key + data + private_key))
    sign_str = LIQPAY_PRIVATE_KEY + incoming_data + LIQPAY_PRIVATE_KEY
    expected_signature = base64.b64encode(hashlib.sha1(sign_str.encode('utf-8')).digest()).decode('utf-8')

    if incoming_signature != expected_signature:
        print("[-] Предупреждение: Невалидная подпись в callback LiqPay!")
        return "Invalid signature", 400

    try:
        # 4. Расшифровываем payload
        decoded_bytes = base64.b64decode(incoming_data)
        payment_info = json.loads(decoded_bytes.decode('utf-8'))

        status = payment_info.get('status')
        order_id = payment_info.get('order_id')

        print(f"[*] Callback обработан для заказа №{order_id}. Статус платежа: {status}")

        # 5. Проверяем успешность платежа
        # success - успешная оплата, wait_secure - платеж на проверке в банке (тоже обрабатываем как успех)
        # sandbox - для тестового режима (если будете тестировать)
        if status in ['success', 'wait_secure', 'sandbox']:
            with sqlite3.connect(DB_NAME) as conn:
                cursor = conn.cursor()

                # Проверяем текущий статус оплаты заказа в базе, чтобы не дублировать логи
                cursor.execute("SELECT payment_status, crm_id FROM orders WHERE id = ?", (order_id,))
                order_row = cursor.fetchone()

                if order_row and order_row[0] != 'Оплачено':
                    crm_id = order_row[1]

                    # Обновляем статусы локально
                    cursor.execute(
                        "UPDATE orders SET payment_status = 'paid', status = 'Оплаченный', status_ua = 'Оплачено' WHERE id = ?",
                        (order_id,)
                    )

                    # Фиксируем операцию в логах заказа
                    log_msg = f"Оплата успешно подтверждена сервером LiqPay (Статус: {status})"
                    cursor.execute(
                        "INSERT INTO order_logs (order_id, message_ru, message_ua, created_at) VALUES (?, ?, ?, ?)",
                        (order_id, log_msg, log_msg, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                    )
                    conn.commit()

                    # 6. Синхронизация статуса с KeepinCRM (перевод на этап 8 - "Оплачено")
                    if crm_id:
                        api_token = get_setting('crm_api_key')
                        if api_token:
                            url = f'https://api.keepincrm.com/v1/agreements/{crm_id}'
                            headers = {
                                'X-Auth-Token': api_token.strip(),
                                'Content-Type': 'application/json'
                            }

                            payload = {
                                'stage_id': 5,  # Меняем этап на "Договір"
                                'custom_fields': [
                                    {'name': 'status_oplati_356', 'value': 'Сплачено'}
                                ]
                            } # Этап "Оплачено"

                            try:
                                requests.patch(url, json=payload, headers=headers, timeout=10)
                                print(f"[+] Статус сделки {crm_id} в KeepinCRM успешно обновлен на этап Оплачено")
                            except Exception as crm_err:
                                print(f"[-] Ошибка отправки статуса в CRM: {crm_err}")

        # Возвращаем LiqPay статус 200 OK, чтобы он знал, что уведомление доставлено успешно
        return "OK", 200

    except Exception as e:
        print(f"[-] Ошибка внутри liqpay_callback: {e}")
        return "Internal server error", 500

@app.route('/superadmin')
@role_required('superadmin')
def superadmin_main_page():
    return send_from_directory('superadmin', 'superadmin.html')

@app.route('/superadmin/login')
def superadmin_login_page():
    return send_from_directory('superadmin', 'login.html')

# 1. Получение всех пользователей для таблицы
@app.route('/api/superadmin/users', methods=['GET'])
@role_required('superadmin')
def superadmin_get_users():
    search = request.args.get('search', '').strip()
    query = "SELECT id, name, surname, email, phone, role FROM users"
    params = []

    if search:
        query += " WHERE email LIKE ? OR name LIKE ? OR surname LIKE ?"
        term = f"%{search}%"
        params = [term, term, term]

    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            rows = cursor.execute(query, params).fetchall()
            users_list = [dict(row) for row in rows]
            return jsonify({"success": True, "users": users_list})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


# 2. Сохранение изменений (или создание нового)
@app.route('/api/superadmin/user/save', methods=['POST'])
@role_required('superadmin')
def superadmin_save_user():
    data = request.json
    user_id = data.get('id')
    name = data.get('name')
    surname = data.get('surname')
    email = data.get('email')
    phone = data.get('phone')
    role = data.get('role')  # 'client', 'manager', 'superadmin'
    new_password = data.get('password')

    try:
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            if user_id:
                # Обновляем существующего
                if new_password and len(new_password.strip()) > 0:
                    pw_hash = generate_password_hash(new_password)
                    cursor.execute('''
                        UPDATE users SET name=?, surname=?, email=?, phone=?, role=?, password=?
                        WHERE id=?
                    ''', (name, surname, email, phone, role, pw_hash, user_id))
                else:
                    cursor.execute('''
                        UPDATE users SET name=?, surname=?, email=?, phone=?, role=?
                        WHERE id=?
                    ''', (name, surname, email, phone, role, user_id))
            else:
                # Создаем нового пользователя
                pw_hash = generate_password_hash(new_password or "123456")
                cursor.execute('''
                    INSERT INTO users (name, surname, email, phone, role, password)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (name, surname, email, phone, role, pw_hash))

            conn.commit()
            return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


# 3. Удаление аккаунта
@app.route('/api/superadmin/user/delete', methods=['POST'])
@role_required('superadmin')
def superadmin_delete_user():
    user_id = request.json.get('id')

    # Защита от удаления самого себя
    if 'user_id' in session and int(user_id) == int(session['user_id']):
        return jsonify({"success": False, "error": "Вы не можете удалить свою собственную учетную запись!"})

    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()
            return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/api/user/status')
def get_user_status():
    has_uid = 'user_id' in session
    uid = session.get('user_id')
    cookie_name = app.config.get('SESSION_COOKIE_NAME', 'rb_session')
    print(
        f"[AUTH_STATUS] has_uid={has_uid} uid={uid} keys={list(session.keys())} "
        f"cookie_rb={bool(request.cookies.get(cookie_name))}",
        flush=True,
    )
    if has_uid:
        if not _is_session_token_valid():
            session.clear()
            return jsonify({"is_logged_in": False})
        return jsonify({
            "is_logged_in": True,
            "user": {
                "id": uid,
                "email": session.get('email'),
                "role": session.get('role')
            }
        })
    return jsonify({"is_logged_in": False})


@app.route('/api/public/contacts', methods=['GET'])
def get_public_contacts():
    phones_json = get_setting('site_phones')
    # Достаем адреса из базы (или ставим значения по умолчанию)
    address_ru = get_setting('site_address_ru') or "г. Шостка, Украина"
    address_ua = get_setting('site_address_ua') or "м. Шостка, Україна"

    try:
        phones = json.loads(phones_json) if phones_json else []
    except:
        phones = []

    return jsonify({
        "success": True,
        "phones": phones,
        "address_ru": address_ru,
        "address_ua": address_ua
    })

@app.route('/api/public/settings', methods=['GET'])
def get_public_settings():
    """Публичный роут для получения реквизитов на странице успеха"""
    keys_to_fetch = ['beneficiary_details', 'edrpou_details', 'iban_details']
    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            placeholders = ','.join(['?'] * len(keys_to_fetch))
            cursor.execute(f"SELECT key, value FROM settings WHERE key IN ({placeholders})", keys_to_fetch)
            rows = cursor.fetchall()
            settings = {row['key']: row['value'] for row in rows}
        return jsonify({"success": True, "settings": settings})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

def get_feed_data(lang):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 1. Получаем настройки фида
    cursor.execute(
        "SELECT key, value FROM settings WHERE key IN ('feed_sku_from', 'feed_sku_to', 'feed_in_stock_only')")
    settings = {row['key']: row['value'] for row in cursor.fetchall()}

    sku_from = settings.get('feed_sku_from', '').strip()
    sku_to = settings.get('feed_sku_to', '').strip()
    in_stock_only = settings.get('feed_in_stock_only', '0')

    # 2. Базовый запрос
    query = f'''
            SELECT 
                id, 
                title_{lang} AS title, 
                description_{lang} AS description, 
                images_json, 
                in_stock, 
                price, 
                unit_type,
                category AS category_slug,
                brand,
                sku
            FROM products
            WHERE is_visible = 1 AND deleted_at IS NULL
        '''

    params = []

    # 3. Применяем фильтры
    if in_stock_only == '1':
        query += " AND in_stock = 1"

    if sku_from and sku_to:
        query += " AND sku >= ? AND sku <= ?"
        params.extend([sku_from, sku_to])
    elif sku_from:
        query += " AND sku >= ?"
        params.append(sku_from)
    elif sku_to:
        query += " AND sku <= ?"
        params.append(sku_to)

    cursor.execute(query, params)
    rows = cursor.fetchall()

    # Подтягиваем названия категорий
    cursor.execute("SELECT slug, title_ru, title_ua FROM categories")
    cat_rows = cursor.fetchall()
    cat_map = {c['slug']: (c['title_ua'] if lang == 'ua' else c['title_ru']) for c in cat_rows}

    conn.close()

    products = []
    domain = "https://radio-box.com.ua"

    for row in rows:
        item = dict(row)
        item['category_name'] = cat_map.get(item['category_slug'], 'General')

        image_url = ""
        if item['images_json']:
            try:
                images = json.loads(item['images_json'])
                if images and isinstance(images, list) and len(images) > 0:
                    img_path = images[0]
                    if img_path.startswith('http'):
                        image_url = img_path
                    else:
                        img_path = img_path.lstrip('/')
                        image_url = f"{domain}/{img_path}"
            except:
                pass

        item['image_url'] = image_url
        products.append(item)

    return products


@app.route('/feed/ua.xml')
@app.route('/feed/merchant_ua.xml')
def merchant_feed_ua():
    products = get_feed_data('ua')
    xml_content = render_template('merchant_feed.xml', products=products, lang='ua')
    return Response(xml_content, mimetype='application/xml')


@app.route('/feed/ru.xml')
@app.route('/feed/merchant_ru.xml')
def merchant_feed_ru():
    products = get_feed_data('ru')
    xml_content = render_template('merchant_feed.xml', products=products, lang='ru')
    return Response(xml_content, mimetype='application/xml')


@app.before_request
def capture_utm_tags():
    if request.path.startswith(('/api/', '/admin', '/superadmin', '/assets/', '/static/')):
        return
    if '.' in request.path.rsplit('/', 1)[-1] and not request.path.endswith('.html'):
        return

    tracking_params = [
        'gclid', 'gbraid', 'wbraid', 'utm_source',
        'utm_medium', 'utm_campaign', 'utm_term', 'utm_content'
    ]
    found = {p: request.args.get(p) for p in tracking_params if request.args.get(p)}
    if not found:
        return

    utm_data = dict(session.get('utm_data') or {})
    before = dict(utm_data)
    utm_data.update(found)
    if utm_data != before:
        session['utm_data'] = utm_data


# === API: КАСТОМНЫЙ ЭКСПОРТ ФИДА ===
@app.route('/api/admin/export_custom_feed', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_export_custom_feed():
    data = request.json
    lang = data.get('lang', 'ru')
    product_ids = data.get('product_ids', [])

    if not product_ids:
        return jsonify({"success": False, "error": "Нет выбранных товаров"})

    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # Узнаем домен сайта для абсолютных ссылок на картинки
            cursor.execute("SELECT value FROM settings WHERE key = 'site_url'")
            domain_row = cursor.fetchone()
            domain = domain_row[0].rstrip('/') if domain_row and domain_row[0] else "https://radio-box.com.ua"

            # Подтягиваем названия категорий
            cursor.execute("SELECT slug, title_ru, title_ua FROM categories")
            cat_rows = cursor.fetchall()
            cat_map = {c['slug']: (c['title_ua'] if lang == 'ua' else c['title_ru']) for c in cat_rows}

            # Достаем только выбранные товары
            placeholders = ','.join(['?'] * len(product_ids))
            query = f'''
                SELECT 
                    id, 
                    title_{lang} AS title, 
                    description_{lang} AS description, 
                    images_json, 
                    in_stock, 
                    price, 
                    unit_type,
                    category AS category_slug,
                    brand
                FROM products
                WHERE id IN ({placeholders}) AND is_visible = 1 AND deleted_at IS NULL
            '''
            cursor.execute(query, product_ids)
            rows = cursor.fetchall()

        products = []
        for row in rows:
            item = dict(row)
            item['category_name'] = cat_map.get(item['category_slug'], 'General')

            image_url = ""
            if item['images_json']:
                try:
                    images = json.loads(item['images_json'])
                    if images and isinstance(images, list) and len(images) > 0:
                        img_path = images[0]
                        if img_path.startswith('http'):
                            image_url = img_path
                        else:
                            img_path = img_path.lstrip('/')
                            image_url = f"{domain}/{img_path}"
                except:
                    pass
            item['image_url'] = image_url
            products.append(item)

        # Рендерим существующий XML шаблон
        xml_content = render_template('merchant_feed.xml', products=products, lang=lang)

        return jsonify({"success": True, "xml": xml_content})
    except Exception as e:
        print(f"Ошибка экспорта фида: {e}")
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/admin/import_prom_reviews', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_import_prom_reviews():
    if 'file' not in request.files:
        return jsonify({"success": False, "error": "Нет файла"})

    file = request.files['file']
    if not file:
        return jsonify({"success": False, "error": "Пустой файл"})

    try:
        wb = openpyxl.load_workbook(file, data_only=True)
        sheet = wb.active
        rows = list(sheet.iter_rows(values_only=True))

        if len(rows) < 2:
            return jsonify({"success": False, "error": "Файл пуст или нет данных"})

        # Создаем словарь заголовков
        headers = {str(h).replace('\ufeff', '').strip().lower(): i for i, h in enumerate(rows[0]) if h}

        def get_val(row, possible_names):
            for n in possible_names:
                key = n.lower().strip()
                if key in headers and row[headers[key]] is not None:
                    return str(row[headers[key]]).strip()
            return ""

        count = 0
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            for row in rows[1:]:
                # Подставь сюда названия колонок, как они называются в выгрузке Прома
                author = get_val(row, ['клиент', 'автор', 'имя', 'client']) or "Аноним"
                comment = get_val(row, ['отзыв', 'текст', 'комментарий', 'comment'])
                reply = get_val(row, ['ответ', 'ответ компании', 'reply'])
                date_str = get_val(row, ['дата', 'date'])

                if not comment:
                    continue  # Пропускаем пустые строки

                # Преобразуем оценку (Пром может отдавать "Отлично", "Хорошо" или звезды)
                rating_raw = get_val(row, ['оценка', 'рейтинг', 'rating']).lower()
                rating = 5
                if 'хорош' in rating_raw or '4' in rating_raw:
                    rating = 4
                elif 'нейтрал' in rating_raw or '3' in rating_raw:
                    rating = 3
                elif 'плох' in rating_raw or '2' in rating_raw:
                    rating = 2
                elif 'очень плох' in rating_raw or '1' in rating_raw:
                    rating = 1

                # Дату берем как есть, или ставим текущую
                if not date_str:
                    date_str = datetime.now().strftime("%d.%m.%Y %H:%M")

                # Вставляем в БД (product_id = 0, так как это отзывы о магазине в целом)
                cursor.execute("""
                    INSERT INTO reviews (product_id, author, rating, comment, date, reply, is_visible) 
                    VALUES (0, ?, ?, ?, ?, ?, 1)
                """, (author, rating, comment, date_str, reply))
                count += 1

            conn.commit()

        return jsonify({"success": True, "message": f"Успешно загружено {count} отзывов"})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


# === API: ПОЛУЧИТЬ СОПУТСТВУЮЩИЕ ТОВАРЫ ДЛЯ АДМИНКИ ===
@app.route('/api/admin/product/<int:pid>/related', methods=['GET'])
@role_required('manager', 'superadmin')
def admin_get_related_products(pid):
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Достаем все товары, которые привязаны к данному pid
        cursor.execute('''
            SELECT p.* FROM products p
            JOIN product_related r ON p.id = r.related_id
            WHERE r.product_id = ? AND p.deleted_at IS NULL
        ''', (pid,))

        rows = cursor.fetchall()
        products = []
        for row in rows:
            p = dict(row)
            try:
                images = json.loads(p['images_json'])
                p['image'] = images[0] if images else ''
            except:
                p['image'] = ''
            products.append(p)

    return jsonify({"success": True, "related": products})


# === API: СОХРАНИТЬ СОПУТСТВУЮЩИЕ ТОВАРЫ ===
@app.route('/api/admin/product/related/save', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_save_related_products():
    data = request.json
    pid = data.get('product_id')
    related_ids = data.get('related_ids', [])  # Список ID связанных товаров [12, 45, 67]

    if not pid:
        return jsonify({"success": False, "error": "No product_id provided"})

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()

        # 1. Удаляем старые связи для этого товара
        cursor.execute("DELETE FROM product_related WHERE product_id = ?", (pid,))

        # 2. Вставляем новые связи
        for rel_id in related_ids:
            if int(pid) != int(rel_id):  # Защита от самосвязывания
                cursor.execute(
                    "INSERT OR IGNORE INTO product_related (product_id, related_id) VALUES (?, ?)",
                    (pid, rel_id)
                )

        conn.commit()

    return jsonify({"success": True})


# === ПУБЛИЧНЫЙ API: СОПУТСТВУЮЩИЕ ТОВАРЫ ДЛЯ СТРАНИЦЫ ТОВАРА ===
@app.route('/api/product/<int:pid>/related', methods=['GET'])
@limiter.exempt
def public_get_related_products(pid):
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute('''
            SELECT p.* FROM products p
            JOIN product_related r ON p.id = r.related_id
            WHERE r.product_id = ? AND p.is_visible = 1 AND p.deleted_at IS NULL AND p.in_stock = 1
        ''', (pid,))

        rows = cursor.fetchall()
        products = []
        for row in rows:
            p = dict(row)
            try:
                images = json.loads(p['images_json'])
                p['image'] = images[0] if images else ''
            except:
                p['image'] = ''
            products.append(p)

    return jsonify({"success": True, "items": products})

def start_midnight_sync_scheduler():
    def scheduler_loop():
        try:
            tz = ZoneInfo("Europe/Kyiv")
        except ZoneInfoNotFoundError:
            tz = None  # Фоллбэк на локальное время ОС (удобно для Windows)

        while True:
            now = datetime.now(tz) if tz else datetime.now()
            # Вычисляем ближайшую полночь (00:00:00 следующего дня)
            next_midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            sleep_seconds = (next_midnight - now).total_seconds()
            time.sleep(max(1, sleep_seconds))

            # Защита от одновременного запуска в нескольких воркерах Gunicorn
            today_str = (datetime.now(tz) if tz else datetime.now()).strftime("%Y-%m-%d")
            lock_file = "sync_crm.lock"
            try:
                if os.path.exists(lock_file):
                    with open(lock_file, "r") as f:
                        if f.read().strip() == today_str:
                            continue
                with open(lock_file, "w") as f:
                    f.write(today_str)

                print(f"[AutoSync {today_str} 00:00] Запуск плановой синхронизации с KeepinCRM...")
                result = run_keepincrm_sync()
                print(f"[AutoSync] Результат: {result}")
            except Exception as e:
                print(f"[AutoSync] Ошибка фоновой задачи: {e}")

    t = threading.Thread(target=scheduler_loop, daemon=True)
    t.start()

start_midnight_sync_scheduler()

# ==========================================
# === СИСТЕМА ЧАТОВ ПОДДЕРЖКИ (ТИКЕТЫ) ===
# ==========================================

@app.route('/admin/<lang>/chats')
@role_required('manager', 'superadmin')
def admin_chats_page(lang):
    if lang not in ['ru', 'ua']:
        return redirect('/admin/ru/chats')
    return send_from_directory(f'admin/{lang}', 'chats.html')


def _stem_search_word(word):
    """Грубый стемминг RU/UA/EN для поиска по корню слова в SQLite LIKE"""
    if len(word) <= 4:
        return word
    if len(word) >= 7:
        return word[:-2]
    return word[:-1]


def build_chat_catalog_context(query_text, lang='ru'):
    """Ищет до 15 подходящих товаров в БД для контекста ИИ-консультанта"""
    site_url = (get_setting('site_url') or 'https://radio-box.com.ua').rstrip('/')
    words = [w.lower() for w in re.findall(r'[а-яА-ЯёЁіІїЇєЄa-zA-Z0-9-]{3,}', query_text or '')]
    stop_words = {
        'привет', 'здравствуйте', 'добрый', 'день', 'подскажите', 'скажите', 'есть', 'купить',
        'цена', 'сколько', 'стоит', 'нужен', 'нужна', 'нужны', 'доброго', 'дня', 'підкажіть',
        'скільки', 'коштує', 'потрібен', 'потрібна', 'потрібні', 'какие', 'какой', 'який', 'які',
        'наличии', 'наявності', 'вас', 'меня', 'мені', 'для', 'или', 'або'
    }
    raw_keywords = list(dict.fromkeys(w for w in words if w not in stop_words))[:6]
    keywords = list(dict.fromkeys(_stem_search_word(w) for w in raw_keywords))

    with sqlite3.connect(DB_NAME) as conn:
        conn.create_function("LOWER", 1, lambda s: s.lower() if s else s)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        rows = []
        if keywords:
            conditions = []
            params = []
            for kw in keywords:
                fixed = _stem_search_word(fix_layout(kw).lower())
                conditions.append("""(
                    LOWER(p.title_ru) LIKE ? OR LOWER(p.title_ua) LIKE ? OR LOWER(p.sku) LIKE ? OR
                    LOWER(p.title_ru) LIKE ? OR LOWER(p.title_ua) LIKE ? OR
                    LOWER(COALESCE(c.title_ru, '')) LIKE ? OR LOWER(COALESCE(c.title_ua, '')) LIKE ?
                )""")
                params.extend([f"%{kw}%", f"%{kw}%", f"%{kw}%", f"%{fixed}%", f"%{fixed}%", f"%{kw}%", f"%{kw}%"])

            # Считаем релевантность по числу совпавших ключевых слов
            score_expr = " + ".join(
                [f"(CASE WHEN LOWER(p.title_ru) LIKE ? OR LOWER(p.title_ua) LIKE ? THEN 2 ELSE 0 END)" for _ in keywords]
            )
            score_params = []
            for kw in keywords:
                score_params.extend([f"%{kw}%", f"%{kw}%"])

            sql = f"""
                SELECT p.id, p.sku, p.title_ru, p.title_ua, p.price, p.in_stock, p.qty_stock, p.unit_type
                FROM products p
                LEFT JOIN categories c ON p.category = c.slug
                WHERE p.is_visible = 1 AND p.deleted_at IS NULL AND ({' OR '.join(conditions)})
                ORDER BY ({score_expr}) DESC, p.in_stock DESC, p.position ASC
                LIMIT 15
            """
            rows = cur.execute(sql, score_params + params).fetchall()

        if not rows:
            rows = cur.execute("""
                SELECT id, sku, title_ru, title_ua, price, in_stock, qty_stock, unit_type
                FROM products
                WHERE is_visible = 1 AND deleted_at IS NULL AND in_stock = 1
                ORDER BY on_index DESC, position ASC
                LIMIT 10
            """).fetchall()

    if not rows:
        return "Каталог временно пуст."

    lines = []
    for r in rows:
        title = r['title_ua'] if lang == 'ua' else r['title_ru']
        stock_str = f"В наличии ({r['qty_stock']} шт.)" if r['in_stock'] else "Нет в наличии"
        link = f"{site_url}/{lang}/product.html?id={r['id']}"
        lines.append(f"- {title} (Арт: {r['sku']}) | Цена: {r['price']} грн | {stock_str} | Ссылка: {link}")
    return "\n".join(lines)

GEMINI_MODELS_CACHE = {"models": [], "updated_at": 0}


def get_available_gemini_models(api_key):
    """Автоматически получает актуальные flash-модели из API Google (кэш на 24 часа)"""
    now = time.time()
    if GEMINI_MODELS_CACHE["models"] and (now - GEMINI_MODELS_CACHE["updated_at"] < 86400):
        return GEMINI_MODELS_CACHE["models"]

    fallback_models = [
        "gemini-flash-lite-latest",
        "gemini-2.5-flash-lite",
        "gemini-flash-latest",
        "gemini-2.5-flash",
    ]

    try:
        r = requests.get(
            f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}",
            timeout=8,
        )
        if r.status_code == 200:
            all_models = r.json().get("models", [])
            valid = []
            for m in all_models:
                methods = m.get("supportedGenerationMethods") or []
                name = (m.get("name") or "").replace("models/", "")
                if (
                    "generateContent" in methods
                    and "flash" in name
                    and not any(bad in name for bad in ("vision", "tts", "image", "audio", "live"))
                ):
                    valid.append(name)

            # Приоритет легким flash-lite моделям и более свежим версиям по имени
            valid.sort(key=lambda x: ("lite" in x, x), reverse=True)
            if valid:
                combined = list(dict.fromkeys(fallback_models[:1] + valid + fallback_models))
                GEMINI_MODELS_CACHE["models"] = combined
                GEMINI_MODELS_CACHE["updated_at"] = now
                return combined
    except Exception as e:
        print(f"[Chat AI] Не удалось получить список моделей: {e}")

    return fallback_models

def is_handoff_trigger_text(text):
    t = (text or "").lower()
    return (
        "передаю запрос менеджеру" in t
        or "передаю диалог менеджеру" in t
        or "передаю звернення менеджеру" in t
        or "передаю діалог менеджеру" in t
        or "передаю менеджеру" in t
    )


def get_handoff_fallback_message(lang='ru'):
    if lang == 'ua':
        return (
            "Залиште, будь ласка, свої контактні дані та (якщо питання щодо замовлення) — номер вашого замовлення. "
            "Коли менеджер звільниться — він зв'яжеться з вами."
        )
    return (
        "Оставьте свои контактные данные и (если вопрос по заказу) - номер своего заказа. "
        "Когда менеджер освободится - то он свяжется с вами."
    )


def finalize_handoff_in_db(ticket_id, lang='ru'):
    """Фиксирует отключение ИИ, пишет fallback-сообщение и поднимает непрочитанное у админа"""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fallback_text = get_handoff_fallback_message(lang)

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        ticket = conn.execute(
            "SELECT id, ai_paused, unread_admin FROM chat_tickets WHERE id = ?",
            (ticket_id,)
        ).fetchone()
        if not ticket:
            return False

        # Защита от повторной вставки того же fallback-сообщения
        existing = conn.execute(
            "SELECT id FROM chat_messages WHERE ticket_id = ? AND sender = 'ai' AND text = ? ORDER BY id DESC LIMIT 1",
            (ticket_id, fallback_text)
        ).fetchone()

        if not existing:
            conn.execute('''
                INSERT INTO chat_messages (ticket_id, sender, text, created_at)
                VALUES (?, 'ai', ?, ?)
            ''', (ticket_id, fallback_text, now_str))

        new_unread_admin = max(int(ticket['unread_admin'] or 0), 1) if not existing else int(ticket['unread_admin'] or 0)

        conn.execute('''
            UPDATE chat_tickets
            SET status = 'open',
                ai_paused = 1,
                unread_admin = ?,
                unread_user = unread_user + ?,
                updated_at = ?
            WHERE id = ?
        ''', (new_unread_admin, 0 if existing else 1, now_str, ticket_id))
        conn.commit()

    return True


def process_pending_handoffs(ticket_id=None, wait_seconds=60):
    """Проверяет тикеты с триггерным сообщением ИИ, по которым прошла минута без ответа менеджера"""
    cutoff_dt = datetime.now() - timedelta(seconds=wait_seconds)

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        if ticket_id:
            tickets = conn.execute(
                "SELECT id, lang, ai_paused FROM chat_tickets WHERE id = ? AND ai_paused = 0",
                (ticket_id,)
            ).fetchall()
        else:
            tickets = conn.execute(
                "SELECT id, lang, ai_paused FROM chat_tickets WHERE status = 'open' AND ai_paused = 0"
            ).fetchall()

        for t in tickets:
            tid = t['id']
            lang = t['lang'] or 'ru'
            msgs = conn.execute(
                "SELECT id, sender, text, created_at FROM chat_messages WHERE ticket_id = ? ORDER BY id DESC LIMIT 20",
                (tid,)
            ).fetchall()
            if not msgs:
                continue

            # Ищем последнее триггерное сообщение ИИ
            trigger_msg = None
            trigger_idx = None
            for idx, m in enumerate(msgs):
                if m['sender'] == 'ai' and is_handoff_trigger_text(m['text']):
                    trigger_msg = m
                    trigger_idx = idx
                    break

            if not trigger_msg:
                continue

            # Если после триггерного сообщения уже отвечал менеджер — таймер не срабатывает
            # (в msgs порядок DESC от новых к старым, поэтому элементы с индексом < trigger_idx новее)
            newer_msgs = msgs[:trigger_idx]
            if any(m['sender'] == 'admin' for m in newer_msgs):
                continue

            try:
                created_dt = datetime.strptime(trigger_msg['created_at'], "%Y-%m-%d %H:%M:%S")
            except Exception:
                continue

            if created_dt <= cutoff_dt:
                finalize_handoff_in_db(tid, lang)


def schedule_handoff_check(ticket_id, delay_seconds=61):
    """Запускает отложенную серверную проверку через 61 сек независимо от открытой вкладки"""
    def _worker():
        time.sleep(delay_seconds)
        try:
            process_pending_handoffs(ticket_id=ticket_id, wait_seconds=60)
        except Exception as e:
            print(f"[Chat Handoff] Ошибка отложенной проверки тикета {ticket_id}: {e}")

    threading.Thread(target=_worker, daemon=True).start()


def generate_gemini_chat_reply(ticket_id, latest_user_text, lang='ru'):
    api_key = (get_setting('gemini_api_key') or os.getenv('GEMINI_API_KEY') or '').strip()
    if not api_key:
        print("[Chat AI] GEMINI_API_KEY не задан ни в настройках админки, ни в .env")
        return None

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        msgs = conn.execute(
            "SELECT sender, text FROM chat_messages WHERE ticket_id = ? ORDER BY id DESC LIMIT 12",
            (ticket_id,)
        ).fetchall()
    msgs = list(reversed(msgs))

    recent_user_queries = " ".join(m['text'] for m in msgs if m['sender'] == 'user')
    search_query_for_catalog = f"{recent_user_queries} {latest_user_text}".strip()
    catalog_ctx = build_chat_catalog_context(search_query_for_catalog, lang)

    system_prompt = (
        f"Ты — вежливый и компетентный онлайн-консультант интернет-магазина радиодеталей, "
        f"паяльного оборудования и измерительных приборов RadioBox (radio-box.com.ua, г. Шостка). "
        f"Отвечай строго на {'украинском' if lang == 'ua' else 'русском'} языке, кратко и по делу.\n"
        f"График обработки заказов: Пн-Пт 09:00-18:00, Сб-Вс 10:00-15:00. "
        f"Доставка: Новая Почта, Укрпочта, Meest, самовывоз в г. Шостка (ул. Свободы, 24). "
        f"Оплата: онлайн картой (LiqPay), наложенный платёж, на счёт ФОП / безнал. "
        f"Контакты менеджера: +38 (093) 072-88-87, +38 (050) 175-57-18, info@radio-box.com.ua.\n"
        f"Никогда не выдумывай товары, цены или наличие — опирайся ТОЛЬКО на список найденных товаров ниже. "
        f"Если подходящий товар есть в списке, укажи его название, цену и прямую ссылку. "
        f"ВАЖНО: выводи ссылки ТОЛЬКО в виде чистого URL (например: https://radio-box.com.ua/ua/product.html?id=123), "
        f"НИКОГДА не оборачивай ссылки в Markdown-разметку [текст](ссылка) и не ставь скобки вплотную к URL. "
        f"Если нужного товара нет или вопрос требует уточнения статуса конкретного заказа/возврата, "
        f"вежливо сообщи, что передаёшь диалог менеджеру — обязательно начни фразу со слов "
        f"\"{'Передаю звернення менеджеру' if lang == 'ua' else 'Передаю запрос менеджеру'}\".\n\n"
        f"Найденные товары из каталога RadioBox:\n{catalog_ctx}"
    )

    contents = []
    for m in msgs:
        role = "model" if m['sender'] in ('ai', 'admin') else "user"
        if contents and contents[-1]["role"] == role:
            contents[-1]["parts"][0]["text"] += "\n" + m['text']
        else:
            contents.append({"role": role, "parts": [{"text": m['text']}]})

    if not contents:
        contents = [{"role": "user", "parts": [{"text": latest_user_text}]}]

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.4,
            "maxOutputTokens": 700
        }
    }

    candidate_models = get_available_gemini_models(api_key)

    for model_name in candidate_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        try:
            resp = requests.post(url, json=payload, timeout=20)
            if resp.status_code == 404:
                GEMINI_MODELS_CACHE["updated_at"] = 0
                continue
            if resp.status_code != 200:
                print(f"[Chat AI] Модель {model_name} вернула {resp.status_code}: {resp.text}")
                continue

            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                continue
            parts = candidates[0].get("content", {}).get("parts") or []
            reply_text = "".join(p.get("text", "") for p in parts).strip()
            if reply_text:
                reply_text = re.sub(r'\[([^\]]+)\]\((https?://[^\s)]+)\)', r'\1: \2', reply_text)
                return reply_text
        except Exception as e:
            print(f"[Chat AI] Исключение на модели {model_name}: {e}")
            continue

    return None


# --- ПУБЛИЧНЫЙ API ПОКУПАТЕЛЯ ---

@app.route('/api/chat/tickets', methods=['GET'])
@limiter.exempt
def public_get_chat_tickets():
    # Эндпоинт работает строго по visitor_token и не должен зависеть от cookie-сессии
    session.modified = False
    visitor_token = request.args.get('token', '').strip()
    if not visitor_token:
        resp = jsonify({"success": True, "tickets": [], "total_unread": 0})
        resp.headers['X-Session-Ignored'] = '1'
        return resp

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute('''
            SELECT t.*,
                   (SELECT text FROM chat_messages WHERE ticket_id = t.id ORDER BY id DESC LIMIT 1) as last_message
            FROM chat_tickets t
            WHERE t.visitor_token = ?
            ORDER BY t.updated_at DESC
        ''', (visitor_token,)).fetchall()

        tickets = [dict(r) for r in rows]
        total_unread = sum(t.get('unread_user', 0) for t in tickets)

    return jsonify({"success": True, "tickets": tickets, "total_unread": total_unread})


@app.route('/api/chat/tickets', methods=['POST'])
@limiter.limit("10 per minute")
def public_create_chat_ticket():
    data = request.json or {}
    visitor_token = str(data.get('token', '')).strip()[:64]
    lang = data.get('lang', 'ru') if data.get('lang') in ('ru', 'ua') else 'ru'
    first_message = str(data.get('message', '')).strip()[:2000]

    if not visitor_token:
        return jsonify({"success": False, "error": "Missing token"}), 400

    user_id = session.get('user_id')
    user_name = ''
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    default_subject = "Новый диалог" if lang == 'ru' else "Новий діалог"
    subject = (first_message[:55] + '...') if len(first_message) > 55 else (first_message or default_subject)

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        if user_id:
            cursor.execute("SELECT name, surname, email FROM users WHERE id = ?", (user_id,))
            u_row = cursor.fetchone()
            if u_row:
                user_name = f"{u_row[0] or ''} {u_row[1] or ''}".strip()
                if not user_name and u_row[2]:
                    user_name = u_row[2].split('@')[0]

        cursor.execute('''
                INSERT INTO chat_tickets (visitor_token, user_id, user_name, lang, subject, status, ai_paused, unread_user, unread_admin, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'open', 0, 0, ?, ?, ?)
            ''', (visitor_token, user_id, user_name, lang, subject, 1 if first_message else 0, now_str, now_str))
        ticket_id = cursor.lastrowid

        if first_message:
            cursor.execute('''
                        INSERT INTO chat_messages (ticket_id, sender, text, created_at)
                        VALUES (?, 'user', ?, ?)
                    ''', (ticket_id, first_message, now_str))

        conn.commit()

        if first_message:
            ai_reply = generate_gemini_chat_reply(ticket_id, first_message, lang)
            if ai_reply:
                ai_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                with sqlite3.connect(DB_NAME) as conn:
                    conn.execute(
                        "INSERT INTO chat_messages (ticket_id, sender, text, created_at) VALUES (?, 'ai', ?, ?)",
                        (ticket_id, ai_reply, ai_now)
                    )
                    conn.execute(
                        "UPDATE chat_tickets SET unread_user = unread_user + 1, updated_at = ? WHERE id = ?",
                        (ai_now, ticket_id)
                    )
                    conn.commit()

                if is_handoff_trigger_text(ai_reply):
                    schedule_handoff_check(ticket_id, delay_seconds=61)

        return jsonify({'success': True, 'ticket_id': ticket_id})

@app.route('/api/chat/tickets/<int:ticket_id>/messages', methods=['GET'])
@limiter.exempt
def public_get_chat_messages(ticket_id):
    process_pending_handoffs(ticket_id=ticket_id, wait_seconds=60)
    visitor_token = request.args.get('token', '').strip()
    mark_read = request.args.get('mark_read', '1') == '1'

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        ticket = conn.execute("SELECT * FROM chat_tickets WHERE id = ? AND visitor_token = ?", (ticket_id, visitor_token)).fetchone()
        if not ticket:
            return jsonify({"success": False, "error": "Ticket not found"}), 404

        if mark_read and ticket['unread_user'] > 0:
            conn.execute("UPDATE chat_tickets SET unread_user = 0 WHERE id = ?", (ticket_id,))
            conn.commit()

        msgs = conn.execute("SELECT * FROM chat_messages WHERE ticket_id = ? ORDER BY id ASC", (ticket_id,)).fetchall()

    return jsonify({
        "success": True,
        "ticket": dict(ticket),
        "messages": [dict(m) for m in msgs]
    })


@app.route('/api/chat/tickets/<int:ticket_id>/messages', methods=['POST'])
@limiter.limit("20 per minute")
def public_send_chat_message(ticket_id):
    data = request.json or {}
    visitor_token = str(data.get('token', '')).strip()
    text = str(data.get('message', '')).strip()[:2000]

    if not text:
        return jsonify({"success": False, "error": "Empty message"}), 400

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        ticket = conn.execute("SELECT * FROM chat_tickets WHERE id = ? AND visitor_token = ?", (ticket_id, visitor_token)).fetchone()
        if not ticket:
            return jsonify({"success": False, "error": "Ticket not found"}), 404

        # Если тикет был дефолтным без темы — ставим первое сообщение как тему
        new_subject = ticket['subject']
        if new_subject in ("Новый диалог", "Новий діалог", ""):
            new_subject = (text[:55] + '...') if len(text) > 55 else text

        conn.execute('''
            INSERT INTO chat_messages (ticket_id, sender, text, created_at)
            VALUES (?, 'user', ?, ?)
        ''', (ticket_id, text, now_str))

        conn.execute('''
                    UPDATE chat_tickets
                    SET status = 'open',
                        subject = ?,
                        unread_admin = unread_admin + 1,
                        updated_at = ?
                    WHERE id = ?
                ''', (new_subject, now_str, ticket_id))
        conn.commit()
        ai_paused = ticket['ai_paused']
        ticket_lang = ticket['lang'] or 'ru'

    if not ai_paused:
        ai_reply = generate_gemini_chat_reply(ticket_id, text, ticket_lang)
        if ai_reply:
            ai_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with sqlite3.connect(DB_NAME) as conn:
                conn.execute('''
                            INSERT INTO chat_messages (ticket_id, sender, text, created_at)
                            VALUES (?, 'ai', ?, ?)
                        ''', (ticket_id, ai_reply, ai_now))
                conn.execute('''
                            UPDATE chat_tickets
                            SET unread_user = unread_user + 1, updated_at = ?
                            WHERE id = ?
                        ''', (ai_now, ticket_id))
                conn.commit()

    return jsonify({"success": True})


# --- API АДМИНКИ ДЛЯ УПРАВЛЕНИЯ ЧАТАМИ ---

@app.route('/api/admin/chats', methods=['GET'])
@role_required('manager', 'superadmin')
@limiter.exempt
def admin_get_chats():
    status_filter = request.args.get('status', 'open')
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        if status_filter == 'all':
            rows = conn.execute('''
                SELECT t.*,
                       (SELECT text FROM chat_messages WHERE ticket_id = t.id ORDER BY id DESC LIMIT 1) as last_message
                FROM chat_tickets t
                ORDER BY t.updated_at DESC
            ''').fetchall()
        else:
            rows = conn.execute('''
                SELECT t.*,
                       (SELECT text FROM chat_messages WHERE ticket_id = t.id ORDER BY id DESC LIMIT 1) as last_message
                FROM chat_tickets t
                WHERE t.status = ?
                ORDER BY t.updated_at DESC
            ''', (status_filter,)).fetchall()

        tickets = [dict(r) for r in rows]
        total_unread = conn.execute("SELECT COALESCE(SUM(unread_admin), 0) FROM chat_tickets WHERE status = 'open'").fetchone()[0]

    user_id = session.get('user_id')
    sound_enabled = True
    if user_id:
        with sqlite3.connect(DB_NAME) as conn:
            row = conn.execute("SELECT sound_enabled FROM users WHERE id = ?", (user_id,)).fetchone()
            if row and row[0] is not None:
                sound_enabled = bool(row[0])
        session['chat_sound_enabled'] = sound_enabled

    return jsonify({
        "success": True,
        "tickets": tickets,
        "total_unread": total_unread,
        "sound_enabled": bool(sound_enabled) if sound_enabled is not None else True,
    })


@app.route('/api/admin/chats/<int:ticket_id>/messages', methods=['GET'])
@role_required('manager', 'superadmin')
@limiter.exempt
def admin_get_chat_messages(ticket_id):
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        ticket = conn.execute("SELECT * FROM chat_tickets WHERE id = ?", (ticket_id,)).fetchone()
        if not ticket:
            return jsonify({"success": False, "error": "Ticket not found"}), 404

        if ticket['unread_admin'] > 0:
            conn.execute("UPDATE chat_tickets SET unread_admin = 0 WHERE id = ?", (ticket_id,))
            conn.commit()

        msgs = conn.execute("SELECT * FROM chat_messages WHERE ticket_id = ? ORDER BY id ASC", (ticket_id,)).fetchall()

    return jsonify({
        "success": True,
        "ticket": dict(ticket),
        "messages": [dict(m) for m in msgs]
    })


@app.route('/api/admin/chats/<int:ticket_id>/reply', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_reply_chat(ticket_id):
    data = request.json or {}
    text = str(data.get('message', '')).strip()[:4000]
    if not text:
        return jsonify({"success": False, "error": "Empty message"}), 400

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with sqlite3.connect(DB_NAME) as conn:
        ticket = conn.execute("SELECT id FROM chat_tickets WHERE id = ?", (ticket_id,)).fetchone()
        if not ticket:
            return jsonify({"success": False, "error": "Ticket not found"}), 404

        conn.execute('''
            INSERT INTO chat_messages (ticket_id, sender, text, created_at)
            VALUES (?, 'admin', ?, ?)
        ''', (ticket_id, text, now_str))

        # Когда админ отвечает вручную, ставим ai_paused = 1, чтобы бот не мешал диалогу
        conn.execute('''
            UPDATE chat_tickets
            SET status = 'open',
                ai_paused = 1,
                unread_admin = 0,
                unread_user = unread_user + 1,
                updated_at = ?
            WHERE id = ?
        ''', (now_str, ticket_id))
        conn.commit()

    return jsonify({"success": True})


@app.route('/api/admin/chats/<int:ticket_id>/toggle_ai', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_toggle_chat_ai(ticket_id):
    data = request.json or {}
    ai_paused = 1 if data.get('ai_paused') else 0
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("UPDATE chat_tickets SET ai_paused = ? WHERE id = ?", (ai_paused, ticket_id))
        conn.commit()
    return jsonify({"success": True, "ai_paused": ai_paused})


@app.route('/api/admin/chats/<int:ticket_id>/status', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_update_chat_status(ticket_id):
    data = request.json or {}
    status = data.get('status')
    if status not in ('open', 'closed'):
        return jsonify({"success": False, "error": "Invalid status"}), 400
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("UPDATE chat_tickets SET status = ? WHERE id = ?", (status, ticket_id))
        conn.commit()
    return jsonify({"success": True})

@app.route('/api/admin/chats/sound', methods=['GET'])
@role_required('manager', 'superadmin')
@limiter.exempt
def admin_get_chat_sound():
    user_id = session.get('user_id')
    enabled = True
    with sqlite3.connect(DB_NAME) as conn:
        row = conn.execute("SELECT sound_enabled FROM users WHERE id = ?", (user_id,)).fetchone()
        if row and row[0] is not None:
            enabled = bool(row[0])
    session['chat_sound_enabled'] = enabled
    return jsonify({"success": True, "sound_enabled": enabled})


@app.route('/api/admin/chats/sound', methods=['POST'])
@role_required('manager', 'superadmin')
def admin_set_chat_sound():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"success": False, "error": "Unauthorized"}), 401

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "Invalid JSON body"}), 400

    if 'enabled' in data:
        raw = data.get('enabled')
        enabled = raw.strip().lower() in ('1', 'true', 'yes', 'on') if isinstance(raw, str) else bool(raw)
    elif 'muted' in data:
        raw = data.get('muted')
        muted = raw.strip().lower() in ('1', 'true', 'yes', 'on') if isinstance(raw, str) else bool(raw)
        enabled = not muted
    else:
        return jsonify({"success": False, "error": "Missing enabled or muted"}), 400

    db_val = 1 if enabled else 0
    with sqlite3.connect(DB_NAME) as conn:
        cur = conn.execute("UPDATE users SET sound_enabled = ? WHERE id = ?", (db_val, user_id))
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"success": False, "error": "User not found"}), 404

    session['chat_sound_enabled'] = enabled
    return jsonify({"success": True, "sound_enabled": enabled})

init_db()

if __name__ == '__main__':
    print("Сервер запущен. Админка: http://127.0.0.1:5000/admin")

    is_debug = os.getenv("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    kwargs = {"host": "0.0.0.0", "port": 5000, "debug": is_debug}
    if not is_debug:
        kwargs["allow_unsafe_werkzeug"] = True
    try:
        app.run(**kwargs)
    except TypeError:
        kwargs.pop("allow_unsafe_werkzeug", None)
        app.run(**kwargs)