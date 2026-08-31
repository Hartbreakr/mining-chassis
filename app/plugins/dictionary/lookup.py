"""Exact-match lookup against the JMdict table, with longest-prefix fallback."""


def lookup(conn, text: str, limit: int = 5) -> list[dict]:
    text = (text or "").strip()
    if not text:
        return []
    results = _exact(conn, text, limit)
    # deinflection is out of scope; try shrinking the text (longest match wins)
    probe = text
    while not results and len(probe) > 1:
        probe = probe[:-1]
        results = _exact(conn, probe, limit)
    return results


def senses(conn, text: str, limit: int = 8) -> list[dict]:
    """Distinct senses for a word: one row per (reading, gloss-head) pair.

    This is what a chooser UI wants — 空 returns そら/から/あき as separate
    options instead of whichever row happened to be first.
    """
    hits = lookup(conn, text, limit=limit * 3)
    seen = set()
    out = []
    for h in hits:
        key = h["reading"]
        if key in seen:
            continue
        seen.add(key)
        out.append(h)
        if len(out) >= limit:
            break
    return out


def _exact(conn, text: str, limit: int) -> list[dict]:
    rows = conn.execute(
        "SELECT kanji, reading, gloss FROM entries WHERE kanji=? OR reading=? LIMIT ?",
        (text, text, limit),
    ).fetchall()
    return [
        {"kanji": r["kanji"], "reading": r["reading"], "gloss": r["gloss"], "matched": text}
        for r in rows
    ]
