"""SQLite store under $DATA_DIR."""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get('DATA_DIR', ROOT / 'data'))

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (slug TEXT PRIMARY KEY, name TEXT NOT NULL, pos INTEGER);
CREATE TABLE IF NOT EXISTS products (slug TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
  price_cents INTEGER NOT NULL, stock INTEGER NOT NULL, description TEXT NOT NULL DEFAULT '', deleted INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, pw TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions (sid TEXT PRIMARY KEY, user_id INTEGER);
CREATE TABLE IF NOT EXISTS cart_items (owner TEXT NOT NULL, slug TEXT NOT NULL, quantity INTEGER NOT NULL, pos INTEGER NOT NULL,
  PRIMARY KEY (owner, slug));
CREATE TABLE IF NOT EXISTS cart_codes (owner TEXT PRIMARY KEY, code TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (seq INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL, user_id INTEGER, sid TEXT,
  name TEXT, email TEXT, address TEXT, subtotal INTEGER, discount INTEGER, code TEXT, shipping INTEGER, tax INTEGER,
  total INTEGER, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS order_items (number TEXT NOT NULL, slug TEXT, name TEXT, price_cents INTEGER, quantity INTEGER, pos INTEGER);
CREATE TABLE IF NOT EXISTS discounts (code TEXT PRIMARY KEY, kind TEXT NOT NULL, value INTEGER NOT NULL, expires TEXT, max_uses INTEGER);
"""


def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA_DIR / 'shop.db', isolation_level=None, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA journal_mode=WAL')
    return db


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()
    return f'scrypt${salt}${h}'


def check_password(password, stored):
    _, salt, _ = stored.split('$')
    return hmac.compare_digest(hash_password(password, salt), stored)


def init(db):
    db.executescript(SCHEMA)
    if not db.execute('SELECT 1 FROM categories LIMIT 1').fetchone():
        seed = json.loads((ROOT / 'products.json').read_text())
        for i, c in enumerate(seed['categories']):
            db.execute('INSERT INTO categories VALUES (?,?,?)', (c['slug'], c['name'], i))
        for p in seed['products']:
            db.execute('INSERT INTO products (slug,name,category,price_cents,stock,description) VALUES (?,?,?,?,?,?)',
                       (p['slug'], p['name'], p['category'], p['price_cents'], p['stock'], p.get('description', '')))
    email = os.environ.get('ADMIN_EMAIL', 'admin@shop.test').strip().lower()
    pw = hash_password(os.environ.get('ADMIN_PASSWORD', 'admin-pass-123'))
    if db.execute('SELECT 1 FROM users WHERE email=?', (email,)).fetchone():
        db.execute('UPDATE users SET pw=?, is_admin=1 WHERE email=?', (pw, email))
    else:
        db.execute('INSERT INTO users (email,pw,is_admin) VALUES (?,?,1)', (email, pw))
