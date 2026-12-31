"""SQLite storage: confirmed orders, and what people corrected (so the same doubt is not asked twice)."""
import sqlite3
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, customer TEXT, message TEXT,
    created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS order_lines(order_id INTEGER REFERENCES orders(id), code TEXT, qty REAL, unit TEXT, raw TEXT);
CREATE TABLE IF NOT EXISTS learned(customer TEXT, phrase TEXT, code TEXT, PRIMARY KEY(customer, phrase));
"""


class Store:
    def __init__(self, path: str = "orders.db"):
        self.path = path
        with closing(self._db()) as db:
            db.executescript(SCHEMA)

    def _db(self):
        return sqlite3.connect(self.path)

    def learned(self) -> dict:
        with closing(self._db()) as db:
            return {(c, p): code for c, p, code in db.execute("SELECT customer, phrase, code FROM learned")}

    def save(self, customer: str, message: str, lines: list[dict]) -> int:
        with closing(self._db()) as db, db:   # one transaction: all lines are saved, or none
            order_id = db.execute("INSERT INTO orders(customer, message) VALUES(?, ?)", (customer, message)).lastrowid
            db.executemany("INSERT INTO order_lines VALUES(?, ?, ?, ?, ?)",
                           [(order_id, l["code"], l["qty"], l["unit"], l["raw"]) for l in lines])
            db.executemany("INSERT OR REPLACE INTO learned VALUES(?, ?, ?)",
                           [(customer, l["phrase"], l["code"]) for l in lines if l.get("corrected") and l["phrase"]])
        return order_id

    def order(self, order_id: int) -> dict | None:
        with closing(self._db()) as db:
            head = db.execute("SELECT customer, created FROM orders WHERE id=?", (order_id,)).fetchone()
            if not head:
                return None
            rows = db.execute("SELECT code, qty, unit FROM order_lines WHERE order_id=?", (order_id,)).fetchall()
        return {"order_id": order_id, "customer": head[0], "created": head[1],
                "lines": [dict(zip(("code", "qty", "unit"), r)) for r in rows]}
