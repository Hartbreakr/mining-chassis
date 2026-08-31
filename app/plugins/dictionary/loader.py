"""Load JMdict (EDRDG, CC BY-SA 4.0) into a SQLite lookup table.

Downloads JMdict_e.gz on first run (about 60MB unpacked) and indexes
entries by kanji and reading for exact-match lookup.
"""
import gzip
import sqlite3
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

JMDICT_URL = "http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz"

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ent_seq INTEGER,
    kanji TEXT,
    reading TEXT,
    gloss TEXT
);
CREATE INDEX IF NOT EXISTS idx_kanji ON entries(kanji);
CREATE INDEX IF NOT EXISTS idx_reading ON entries(reading);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def init_dict_db(path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def is_loaded(conn) -> bool:
    row = conn.execute("SELECT value FROM meta WHERE key='loaded'").fetchone()
    return bool(row and row["value"] == "1")


def download_jmdict(dest: Path) -> Path:
    """Download JMdict_e.gz to dest atomically (tmp file + rename)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(JMDICT_URL, timeout=120) as resp, open(tmp, "wb") as out:
        expected = int(resp.headers.get("Content-Length", 0))
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    if expected and tmp.stat().st_size != expected:
        tmp.unlink(missing_ok=True)
        raise IOError(f"truncated download: got {tmp.stat().st_size if tmp.exists() else 0} of {expected} bytes")
    tmp.replace(dest)
    return dest


def load_jmdict(conn, gz_path: Path, limit: int | None = None) -> int:
    """Parse the JMdict XML and insert entries. Returns count inserted."""
    count = 0
    with gzip.open(gz_path, "rb") as fh:
        # iterparse to keep memory bounded
        context = ET.iterparse(fh, events=("end",))
        batch = []
        for _event, elem in context:
            if elem.tag != "entry":
                continue
            ent_seq = int(elem.findtext("ent_seq", "0"))
            kanjis = [k.findtext("keb", "") for k in elem.findall("k_ele")] or [""]
            readings = [r.findtext("reb", "") for r in elem.findall("r_ele")] or [""]
            glosses = []
            for sense in elem.findall("sense"):
                glosses.extend(g.text or "" for g in sense.findall("gloss"))
            gloss = "; ".join(g for g in glosses if g)[:500]
            for kanji in kanjis:
                for reading in readings:
                    batch.append((ent_seq, kanji, reading, gloss))
            count += 1
            elem.clear()
            if len(batch) >= 5000:
                conn.executemany(
                    "INSERT INTO entries(ent_seq, kanji, reading, gloss) VALUES (?,?,?,?)", batch)
                conn.commit()
                batch = []
            if limit and count >= limit:
                break
        if batch:
            conn.executemany(
                "INSERT INTO entries(ent_seq, kanji, reading, gloss) VALUES (?,?,?,?)", batch)
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('loaded','1')")
    conn.commit()
    return count


def ensure_dictionary(conn, data_dir: Path) -> bool:
    """Download + load JMdict if not already loaded. Returns loaded state.

    Retries once with a fresh download if the existing gz is corrupt/truncated.
    """
    if is_loaded(conn):
        return True
    gz = data_dir / "JMdict_e.gz"
    for attempt in (1, 2):
        if not gz.exists():
            try:
                download_jmdict(gz)
            except Exception:
                return False
        try:
            conn.execute("DELETE FROM entries")
            conn.commit()
            load_jmdict(conn, gz)
            return True
        except Exception:
            gz.unlink(missing_ok=True)  # corrupt — force re-download on retry
    return False
