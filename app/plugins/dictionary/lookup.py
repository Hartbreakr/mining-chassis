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


def _exact(conn, text: str, limit: int) -> list[dict]:
    rows = conn.execute(
        "SELECT kanji, reading, gloss FROM entries WHERE kanji=? OR reading=? LIMIT ?",
        (text, text, limit),
    ).fetchall()
    return [
        {"kanji": r["kanji"], "reading": r["reading"], "gloss": r["gloss"], "matched": text}
        for r in rows
    ]
