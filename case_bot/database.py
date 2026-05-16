import sqlite3
import time
from contextlib import contextmanager

DB_PATH = "bot_data.db"


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT DEFAULT '',
            balance INTEGER DEFAULT 1000,
            total_opened INTEGER DEFAULT 0,
            total_earned INTEGER DEFAULT 0,
            registered_at INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            item_name TEXT,
            item_rarity TEXT,
            item_value INTEGER,
            obtained_at INTEGER,
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        );

        CREATE TABLE IF NOT EXISTS market_listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            seller_id INTEGER,
            item_id INTEGER,
            price INTEGER,
            listed_at INTEGER,
            FOREIGN KEY(seller_id) REFERENCES users(user_id),
            FOREIGN KEY(item_id) REFERENCES inventory(id)
        );

        CREATE TABLE IF NOT EXISTS auctions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            seller_id INTEGER,
            item_id INTEGER,
            start_price INTEGER,
            current_price INTEGER,
            current_bidder INTEGER DEFAULT 0,
            ends_at INTEGER,
            active INTEGER DEFAULT 1,
            FOREIGN KEY(seller_id) REFERENCES users(user_id),
            FOREIGN KEY(item_id) REFERENCES inventory(id)
        );

        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_user INTEGER,
            to_user INTEGER,
            offer_item_id INTEGER,
            request_item_id INTEGER,
            status TEXT DEFAULT 'pending',
            created_at INTEGER,
            FOREIGN KEY(from_user) REFERENCES users(user_id),
            FOREIGN KEY(to_user) REFERENCES users(user_id)
        );

        CREATE TABLE IF NOT EXISTS luck_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            multiplier REAL DEFAULT 1.0,
            expires_at INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS promo_codes (
            code TEXT PRIMARY KEY,
            reward INTEGER,
            max_uses INTEGER DEFAULT 1,
            used INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS promo_used (
            user_id INTEGER,
            code TEXT,
            PRIMARY KEY(user_id, code)
        );
        """)


def get_user(user_id):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
        return dict(row) if row else None


def create_user(user_id, username=""):
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, username, balance, registered_at) VALUES (?,?,1000,?)",
            (user_id, username, int(time.time()))
        )


def update_balance(user_id, amount):
    with get_db() as conn:
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, user_id))


def get_balance(user_id):
    user = get_user(user_id)
    return user["balance"] if user else 0


def add_to_inventory(user_id, item_name, item_rarity, item_value):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO inventory (user_id, item_name, item_rarity, item_value, obtained_at) VALUES (?,?,?,?,?)",
            (user_id, item_name, item_rarity, item_value, int(time.time()))
        )
        conn.execute("UPDATE users SET total_opened = total_opened + 1, total_earned = total_earned + ? WHERE user_id=?",
                     (item_value, user_id))


def get_inventory(user_id):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM inventory WHERE user_id=?", (user_id,)).fetchall()
        return [dict(r) for r in rows]


def get_item(item_id):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM inventory WHERE id=?", (item_id,)).fetchone()
        return dict(row) if row else None


def remove_item(item_id):
    with get_db() as conn:
        conn.execute("DELETE FROM inventory WHERE id=?", (item_id,))


def transfer_item(item_id, new_owner_id):
    with get_db() as conn:
        conn.execute("UPDATE inventory SET user_id=? WHERE id=?", (new_owner_id, item_id))


# --- Market ---
def create_listing(seller_id, item_id, price):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO market_listings (seller_id, item_id, price, listed_at) VALUES (?,?,?,?)",
            (seller_id, item_id, price, int(time.time()))
        )


def get_listings(limit=20):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT m.*, i.item_name, i.item_rarity FROM market_listings m JOIN inventory i ON m.item_id=i.id ORDER BY m.listed_at DESC LIMIT ?",
            (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_listing(listing_id):
    with get_db() as conn:
        row = conn.execute(
            "SELECT m.*, i.item_name, i.item_rarity, i.item_value FROM market_listings m JOIN inventory i ON m.item_id=i.id WHERE m.id=?",
            (listing_id,)
        ).fetchone()
        return dict(row) if row else None


def remove_listing(listing_id):
    with get_db() as conn:
        conn.execute("DELETE FROM market_listings WHERE id=?", (listing_id,))


# --- Auctions ---
def create_auction(seller_id, item_id, start_price, duration_sec):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO auctions (seller_id, item_id, start_price, current_price, ends_at) VALUES (?,?,?,?,?)",
            (seller_id, item_id, start_price, start_price, int(time.time()) + duration_sec)
        )


def get_active_auctions(limit=20):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT a.*, i.item_name, i.item_rarity FROM auctions a JOIN inventory i ON a.item_id=i.id WHERE a.active=1 AND a.ends_at > ? ORDER BY a.ends_at ASC LIMIT ?",
            (int(time.time()), limit)
        ).fetchall()
        return [dict(r) for r in rows]


def get_auction(auction_id):
    with get_db() as conn:
        row = conn.execute(
            "SELECT a.*, i.item_name, i.item_rarity FROM auctions a JOIN inventory i ON a.item_id=i.id WHERE a.id=?",
            (auction_id,)
        ).fetchone()
        return dict(row) if row else None


def place_bid(auction_id, bidder_id, amount):
    with get_db() as conn:
        conn.execute(
            "UPDATE auctions SET current_price=?, current_bidder=? WHERE id=?",
            (amount, bidder_id, auction_id)
        )


def close_auction(auction_id):
    with get_db() as conn:
        conn.execute("UPDATE auctions SET active=0 WHERE id=?", (auction_id,))


# --- Trades ---
def create_trade(from_user, to_user, offer_item_id, request_item_id):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO trades (from_user, to_user, offer_item_id, request_item_id, status, created_at) VALUES (?,?,?,?,?,?)",
            (from_user, to_user, offer_item_id, request_item_id, "pending", int(time.time()))
        )


def get_pending_trades(user_id):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM trades WHERE to_user=? AND status='pending'", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_trade(trade_id):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM trades WHERE id=?", (trade_id,)).fetchone()
        return dict(row) if row else None


def update_trade_status(trade_id, status):
    with get_db() as conn:
        conn.execute("UPDATE trades SET status=? WHERE id=?", (status, trade_id))


# --- Luck Events ---
def get_luck_multiplier():
    with get_db() as conn:
        row = conn.execute(
            "SELECT multiplier FROM luck_events WHERE expires_at > ? ORDER BY id DESC LIMIT 1",
            (int(time.time()),)
        ).fetchone()
        return row["multiplier"] if row else 1.0


def set_luck_event(multiplier, duration_sec):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO luck_events (multiplier, expires_at) VALUES (?,?)",
            (multiplier, int(time.time()) + duration_sec)
        )


# --- Promo ---
def create_promo(code, reward, max_uses):
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO promo_codes (code, reward, max_uses, used) VALUES (?,?,?,0)",
            (code, reward, max_uses)
        )


def use_promo(user_id, code):
    with get_db() as conn:
        promo = conn.execute("SELECT * FROM promo_codes WHERE code=?", (code,)).fetchone()
        if not promo:
            return None, "Промокод не найден"
        if promo["used"] >= promo["max_uses"]:
            return None, "Промокод исчерпан"
        existing = conn.execute("SELECT * FROM promo_used WHERE user_id=? AND code=?", (user_id, code)).fetchone()
        if existing:
            return None, "Вы уже использовали этот промокод"
        conn.execute("UPDATE promo_codes SET used = used + 1 WHERE code=?", (code,))
        conn.execute("INSERT INTO promo_used (user_id, code) VALUES (?,?)", (user_id, code))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (promo["reward"], user_id))
        return promo["reward"], "OK"


def get_all_users_count():
    with get_db() as conn:
        row = conn.execute("SELECT COUNT(*) as cnt FROM users").fetchone()
        return row["cnt"]


def get_top_users(limit=10):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY balance DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
