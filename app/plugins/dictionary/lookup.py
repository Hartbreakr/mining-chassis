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
    """Distinct senses for a word: one row per (kanji, reading) pair.

    Keying on the pair matters both ways:
    - 空 (one kanji, many readings) → そら / から / あき rows
    - らいしゅう (one reading, many kanji) → 来週 / 来襲 rows — dedupe by
      reading alone once collapsed these into whichever came first and
      mined "enemy raid" instead of "next week".
    """
    hits = lookup(conn, text, limit=limit * 3)
    seen = set()
    out = []
    for h in hits:
        key = (h["kanji"], h["reading"])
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
