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
        interval = 1.0
    elif repetitions == 1:
        interval = 6.0
    else:
        interval = interval_days * ease
    if grade == EASY:
        ease = ease + 0.15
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


def stats(conn) -> dict:
    total = conn.execute("SELECT COUNT(*) c FROM reviews").fetchone()["c"]
    due = conn.execute(
        "SELECT COUNT(*) c FROM reviews WHERE due <= ?", (time.time(),)).fetchone()["c"]
    return {"total": total, "due": due}
