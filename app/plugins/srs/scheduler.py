"""SM-2 spaced repetition scheduler."""
import time

# grades: 0 = again, 1 = good, 2 = easy
AGAIN, GOOD, EASY = 0, 1, 2
DAY = 86400.0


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


def due_notes(conn, limit: int = 50) -> list[int]:
    now = time.time()
    rows = conn.execute(
        "SELECT note_id FROM reviews WHERE due <= ? ORDER BY due LIMIT ?", (now, limit)
    ).fetchall()
    return [r["note_id"] for r in rows]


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


def stats(conn) -> dict:
    total = conn.execute("SELECT COUNT(*) c FROM reviews").fetchone()["c"]
    now = time.time()
    due = conn.execute(
        "SELECT COUNT(*) c FROM reviews WHERE due <= ?", (now,)).fetchone()["c"]
    day_start = now - (now % DAY)
    mined_today = conn.execute(
        "SELECT COUNT(*) c FROM notes WHERE created_at >= ?", (day_start,)).fetchone()["c"]
    learned = conn.execute(
        "SELECT COUNT(*) c FROM reviews WHERE repetitions >= 2").fetchone()["c"]
    nxt = conn.execute(
        "SELECT MIN(due) d FROM reviews WHERE due > ?", (now,)).fetchone()["d"]
    next_due_hours = round((nxt - now) / 3600, 1) if nxt else None
    return {"total": total, "due": due, "mined_today": mined_today,
            "learned": learned, "next_due_hours": next_due_hours}
