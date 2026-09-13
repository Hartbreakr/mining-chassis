"""SM-2 spaced repetition scheduler + study-session queue.

Study sessions are scoped to a *category* (a deck) or to everything. Card
order inside a session is controlled by a study-order mode:

  shuffle   — all due cards in random order (default; breaks up the
              insertion-order runs you get when a batch import gives every
              card the same due time)
  interleave— shuffle, but round-robin across decks so no single deck
              dominates a stretch of the session
  oldest    — most-overdue first (classic Anki behaviour)
  newest    — most recently added first

Shuffles are seeded per (mode, day) so refreshing the page doesn't reorder
the queue underneath you mid-session; the order changes each day.
"""
import random
import time

# grades: 0 = again, 1 = good, 2 = easy
AGAIN, GOOD, EASY = 0, 1, 2
DAY = 86400.0

ORDER_MODES = ("shuffle", "interleave", "oldest", "newest")
DEFAULT_ORDER = "shuffle"


def schedule(ease: float, interval_days: float, repetitions: int, grade: int):
    """Return (ease, interval_days, repetitions) after one review."""
    if grade == AGAIN:
        return max(1.3, ease - 0.2), 1.0 / 144.0, 0  # retry in ~10 min
    if repetitions == 0:
        # Anki-style graduation: Good 1d, Easy jumps straight to 4d
        interval = 4.0 if grade == EASY else 1.0
    elif repetitions == 1:
        interval = 6.0
    else:
        interval = interval_days * ease
    if grade == EASY:
        ease = ease + 0.15
        if repetitions > 0:
            interval *= 1.3
    else:
        ease = max(1.3, ease - 0.02)
    return ease, interval, repetitions + 1


def review(conn, note_id: int, grade: int) -> dict:
    row = conn.execute("SELECT * FROM reviews WHERE note_id=?", (note_id,)).fetchone()
    if not row:
        raise ValueError(f"no review row for note {note_id}")
    ease, interval, reps = schedule(
        row["ease"], row["interval_days"], row["repetitions"], grade)
    due = time.time() + interval * DAY
    conn.execute(
        "UPDATE reviews SET ease=?, interval_days=?, repetitions=?, due=? WHERE note_id=?",
        (ease, interval, reps, due, note_id),
    )
    conn.commit()
    return {"note_id": note_id, "ease": ease, "interval_days": interval,
            "repetitions": reps, "due": due}


# ---------- study queue ----------

def _due_rows(conn, deck: str | None = None, now: float | None = None):
    """(note_id, deck, due, created_at) for every due card, optionally one deck."""
    now = time.time() if now is None else now
    sql = ("SELECT r.note_id, n.deck, r.due, n.created_at "
           "FROM reviews r JOIN notes n ON n.id = r.note_id WHERE r.due <= ?")
    args: list = [now]
    if deck:
        sql += " AND n.deck = ?"
        args.append(deck)
    return conn.execute(sql, args).fetchall()


def _session_seed(mode: str, deck: str | None, now: float) -> int:
    """Stable within a calendar day so a page refresh keeps the same order."""
    return hash((mode, deck or "", int(now // DAY))) & 0xFFFFFFFF


def order_queue(rows, mode: str, deck: str | None = None,
                now: float | None = None, seed: int | None = None) -> list[int]:
    """Order due rows into a study queue of note ids per `mode`."""
    now = time.time() if now is None else now
    mode = mode if mode in ORDER_MODES else DEFAULT_ORDER
    rows = list(rows)
    if mode == "oldest":
        rows.sort(key=lambda r: r["due"])
        return [r["note_id"] for r in rows]
    if mode == "newest":
        rows.sort(key=lambda r: -r["created_at"])
        return [r["note_id"] for r in rows]

    rng = random.Random(_session_seed(mode, deck, now) if seed is None else seed)
    rng.shuffle(rows)
    if mode == "shuffle":
        return [r["note_id"] for r in rows]

    # interleave: round-robin across decks, each deck's own order already shuffled
    buckets: dict[str, list] = {}
    for r in rows:
        buckets.setdefault(r["deck"], []).append(r["note_id"])
    order = list(buckets)
    rng.shuffle(order)
    out: list[int] = []
    while any(buckets.values()):
        for d in order:
            if buckets[d]:
                out.append(buckets[d].pop())
    return out


def due_notes(conn, limit: int = 50, deck: str | None = None,
              mode: str = DEFAULT_ORDER) -> list[int]:
    """Study queue: due note ids, scoped to `deck` (None = all), ordered per `mode`."""
    now = time.time()
    return order_queue(_due_rows(conn, deck, now), mode, deck, now)[:limit]


def preview_intervals(conn, note_id: int) -> dict:
    """What each grade would schedule — for Anki-style button labels."""
    row = conn.execute("SELECT * FROM reviews WHERE note_id=?", (note_id,)).fetchone()
    if not row:
        return {}
    out = {}
    for grade, label in ((AGAIN, "again"), (GOOD, "good"), (EASY, "easy")):
        _, interval, _ = schedule(row["ease"], row["interval_days"],
                                  row["repetitions"], grade)
        out[label] = _human_interval(interval)
    return out


def _human_interval(days: float) -> str:
    if days < 1:
        mins = round(days * 24 * 60)
        return f"{mins}m" if mins < 60 else f"{round(days*24)}h"
    if days < 30:
        return f"{round(days)}d"
    return f"{days/30:.1f}mo"


# ---------- stats ----------

def stats(conn, deck: str | None = None) -> dict:
    """Overall stats, or one deck's when `deck` is given."""
    now = time.time()
    where, args = ("WHERE n.deck = ?", [deck]) if deck else ("", [])
    base = "FROM reviews r JOIN notes n ON n.id = r.note_id " + where

    def one(sql, extra=()):
        return conn.execute(sql, [*args, *extra]).fetchone()

    total = one(f"SELECT COUNT(*) c {base}")["c"]
    due = one(f"SELECT COUNT(*) c {base} {'AND' if where else 'WHERE'} r.due <= ?", (now,))["c"]
    learned = one(f"SELECT COUNT(*) c {base} {'AND' if where else 'WHERE'} r.repetitions >= 2")["c"]
    day_start = now - (now % DAY)
    mined_today = one(
        f"SELECT COUNT(*) c FROM notes n {where} {'AND' if where else 'WHERE'} n.created_at >= ?",
        (day_start,))["c"]
    nxt = one(f"SELECT MIN(r.due) d {base} {'AND' if where else 'WHERE'} r.due > ?", (now,))["d"]
    next_due_hours = round((nxt - now) / 3600, 1) if nxt else None
    return {"total": total, "due": due, "mined_today": mined_today,
            "learned": learned, "next_due_hours": next_due_hours}


def deck_stats(conn) -> list[dict]:
    """Per-deck card counts for the study picker: [{deck, total, due, learned}]."""
    now = time.time()
    rows = conn.execute(
        """SELECT d.name AS deck,
                  COUNT(n.id) AS total,
                  COALESCE(SUM(CASE WHEN r.due <= ? THEN 1 ELSE 0 END), 0) AS due,
                  COALESCE(SUM(CASE WHEN r.repetitions >= 2 THEN 1 ELSE 0 END), 0) AS learned
           FROM decks d
           LEFT JOIN notes n ON n.deck = d.name
           LEFT JOIN reviews r ON r.note_id = n.id
           GROUP BY d.name ORDER BY d.name""", (now,)).fetchall()
    return [dict(r) for r in rows]
