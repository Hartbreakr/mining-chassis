"""SQLite storage: decks, models, notes, reviews, prefs."""
import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS decks (
    name TEXT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS models (
    name TEXT PRIMARY KEY,
    fields_json TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY,
    deck TEXT NOT NULL,
    model TEXT NOT NULL,
    fields_json TEXT NOT NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    note_id INTEGER PRIMARY KEY REFERENCES notes(id) ON DELETE CASCADE,
    ease REAL NOT NULL DEFAULT 2.5,
    interval_days REAL NOT NULL DEFAULT 0,
    repetitions INTEGER NOT NULL DEFAULT 0,
    due REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS prefs (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def init_db(path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # Required for ON DELETE CASCADE (notes->reviews) to actually fire, else
    # deleting a note leaves a phantom review row that counts as due forever.
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO decks(name) VALUES ('Default')")
    conn.execute(
        "INSERT OR IGNORE INTO models(name, fields_json) VALUES ('Basic', ?)",
        (json.dumps(["Front", "Back"]),),
    )
    conn.commit()
    return conn


def _now_ms() -> int:
    return int(time.time() * 1000)


def add_note(conn, deck: str, model: str, fields: dict, tags: list | None = None) -> int:
    nid = _now_ms()
    # avoid id collision on fast successive adds
    while conn.execute("SELECT 1 FROM notes WHERE id=?", (nid,)).fetchone():
        nid += 1
    conn.execute("INSERT OR IGNORE INTO decks(name) VALUES (?)", (deck,))
    conn.execute(
        "INSERT OR IGNORE INTO models(name, fields_json) VALUES (?, ?)",
        (model, json.dumps(list(fields.keys()))),
    )
    conn.execute(
        "INSERT INTO notes(id, deck, model, fields_json, tags_json, created_at) VALUES (?,?,?,?,?,?)",
        (nid, deck, model, json.dumps(fields, ensure_ascii=False),
         json.dumps(tags or [], ensure_ascii=False), time.time()),
    )
    conn.execute(
        "INSERT INTO reviews(note_id, due) VALUES (?, ?)", (nid, time.time()),
    )
    conn.commit()
    return nid


def _row_to_note(row) -> dict:
    return {
        "id": row["id"],
        "deck": row["deck"],
        "model": row["model"],
        "fields": json.loads(row["fields_json"]),
        "tags": json.loads(row["tags_json"]),
        "created_at": row["created_at"],
    }


def find_notes(conn, query: str = "") -> list[dict]:
    """Minimal Anki-query support: 'deck:X', 'tag:X', field content, or everything."""
    q = (query or "").strip()
    if q.startswith("deck:"):
        deck = q[5:].strip('"')
        if deck == "current":
            rows = conn.execute("SELECT * FROM notes").fetchall()
        else:
            rows = conn.execute("SELECT * FROM notes WHERE deck=?", (deck,)).fetchall()
    elif q.startswith("tag:"):
        tag = q[4:].strip('"')
        rows = [r for r in conn.execute("SELECT * FROM notes").fetchall()
                if tag in json.loads(r["tags_json"])]
    elif q:
        like = f"%{q}%"
        rows = conn.execute("SELECT * FROM notes WHERE fields_json LIKE ?", (like,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM notes").fetchall()
    return [_row_to_note(r) for r in rows]


def notes_info(conn, note_ids: list[int]) -> list[dict]:
    out = []
    for nid in note_ids:
        row = conn.execute("SELECT * FROM notes WHERE id=?", (nid,)).fetchone()
        if row:
            n = _row_to_note(row)
            out.append({
                "noteId": n["id"],
                "modelName": n["model"],
                "tags": n["tags"],
                "fields": {k: {"value": v, "order": i} for i, (k, v) in enumerate(n["fields"].items())},
            })
    return out


def deck_names(conn) -> list[str]:
    return [r["name"] for r in conn.execute("SELECT name FROM decks ORDER BY name")]


def model_names(conn) -> list[str]:
    return [r["name"] for r in conn.execute("SELECT name FROM models ORDER BY name")]


def model_field_names(conn, model: str) -> list[str]:
    row = conn.execute("SELECT fields_json FROM models WHERE name=?", (model,)).fetchone()
    return json.loads(row["fields_json"]) if row else []


def get_pref(conn, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM prefs WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_pref(conn, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO prefs(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
    conn.commit()


# ---------- Browse / manage ----------

def list_notes(conn, deck: str = "", q: str = "") -> list[dict]:
    """All notes (optionally filtered by deck and/or text) with SRS state."""
    rows = conn.execute(
        """SELECT n.id, n.deck, n.model, n.fields_json, n.tags_json, n.created_at,
                  r.due, r.interval_days, r.repetitions
           FROM notes n LEFT JOIN reviews r ON r.note_id = n.id
           WHERE (? = '' OR n.deck = ?) AND (? = '' OR n.fields_json LIKE ?)
           ORDER BY n.created_at DESC""",
        (deck, deck, q, f"%{q}%"),
    ).fetchall()
    out = []
    for r in rows:
        n = _row_to_note(r)
        n["due"] = r["due"]
        n["interval_days"] = r["interval_days"]
        n["repetitions"] = r["repetitions"]
        out.append(n)
    return out


def update_note(conn, nid: int, fields: dict | None = None,
                deck: str | None = None, tags: list | None = None) -> bool:
    row = conn.execute("SELECT * FROM notes WHERE id=?", (nid,)).fetchone()
    if not row:
        return False
    n = _row_to_note(row)
    if fields is not None:
        n["fields"] = fields
    if deck is not None:
        n["deck"] = deck
        conn.execute("INSERT OR IGNORE INTO decks(name) VALUES (?)", (deck,))
    if tags is not None:
        n["tags"] = tags
    conn.execute(
        "UPDATE notes SET deck=?, fields_json=?, tags_json=? WHERE id=?",
        (n["deck"], json.dumps(n["fields"], ensure_ascii=False),
         json.dumps(n["tags"], ensure_ascii=False), nid),
    )
    conn.commit()
    return True


def delete_note(conn, nid: int) -> bool:
    # Belt-and-suspenders: delete the review row too. The reviews table has
    # ON DELETE CASCADE, but SQLite only honors it when PRAGMA foreign_keys=ON
    # (set in init_db); older connections may not have it.
    conn.execute("DELETE FROM reviews WHERE note_id=?", (nid,))
    cur = conn.execute("DELETE FROM notes WHERE id=?", (nid,))
    conn.commit()
    return cur.rowcount > 0


def add_deck(conn, name: str) -> bool:
    name = name.strip()
    if not name:
        return False
    conn.execute("INSERT OR IGNORE INTO decks(name) VALUES (?)", (name,))
    conn.commit()
    return True


def rename_deck(conn, old: str, new: str) -> bool:
    new = new.strip()
    if not new or new == old:
        return False
    conn.execute("INSERT OR IGNORE INTO decks(name) VALUES (?)", (new,))
    conn.execute("UPDATE notes SET deck=? WHERE deck=?", (new, old))
    conn.execute("DELETE FROM decks WHERE name=?", (old,))
    conn.commit()
    return True


def delete_deck(conn, name: str, move_to: str = "Default") -> bool:
    """Delete a deck; its cards move to `move_to` (never silently lost)."""
    if name == "Default":
        return False
    conn.execute("INSERT OR IGNORE INTO decks(name) VALUES (?)", (move_to,))
    conn.execute("UPDATE notes SET deck=? WHERE deck=?", (move_to, name))
    conn.execute("DELETE FROM decks WHERE name=?", (name,))
    conn.commit()
    return True
