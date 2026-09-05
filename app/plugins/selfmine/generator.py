"""Self-mine: turn a bare word into a fully fledged mined card.

Pipeline: JMdict lookup -> LLM (example sentence + explanation) -> image
(Openverse, CC-licensed, no API key) -> note in the SRS.

Every stage degrades gracefully: no dictionary entry, no LLM, or no image
still yields a usable card with whatever could be generated.
"""
import json
import re
import urllib.parse
import urllib.request

OPENVERSE_API = "https://api.openverse.org/v1/images/?page_size=1&license_type=all-cc&q="

LLM_PROMPT = """You are helping a beginner Japanese learner (JLPT N5, knows kana and ~40 kanji) build a flashcard for the word: {word}
Dictionary entry (JMdict): {entry}

Reply with ONLY a JSON object, no markdown fences, in this exact shape:
{{"sentence": "<short natural Japanese example sentence using the word, N5-level grammar>",
  "sentence_en": "<its English translation>",
  "explanation": "<2-3 short sentences: what the word means in practice, nuance a dictionary misses, and one usage tip. Plain language.>",
  "image_query": "<2-4 simple English words describing a concrete image for this word>"}}"""


def _parse_llm_json(raw: str) -> dict:
    """Extract the first JSON object from LLM output (tolerates fences/noise)."""
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except Exception:
        return {}


def fetch_image(query: str, media_dir, fetcher=None) -> str:
    """Search a CC image and save the top thumbnail. Returns filename or ''.

    Tries Openverse first (no API key, occasionally flaky/empty), then falls
    back to Wikimedia Commons (also no key, CC-licensed). Each source is tried
    with the full query, then its first word, before giving up.
    """
    fetcher = fetcher or _http_fetch
    first_word = query.split()[0] if query.split() else ""
    fallback_queries = [q for q in (query, first_word) if q]
    for q in fallback_queries:
        for fn in (_fetch_openverse, _fetch_commons):
            try:
                fname = fn(q, media_dir, fetcher)
                if fname:
                    return fname
            except Exception:
                continue
    return ""


def _save_img(fetcher, url: str, slug: str, media_dir) -> str:
    img = fetcher(url, binary=True)
    if not img:
        return ""
    ext = ".jpg" if img[:2] == b"\xff\xd8" else ".png"
    fname = "selfmine_" + re.sub(r"[^a-zA-Z0-9]+", "_", slug)[:40] + ext
    (media_dir / fname).write_bytes(img)
    return fname


def _fetch_openverse(query: str, media_dir, fetcher) -> str:
    data = json.loads(fetcher(OPENVERSE_API + urllib.parse.quote(query)))
    results = data.get("results") or []
    for r in results:
        url = r.get("thumbnail") or r.get("url", "")
        if url:
            fname = _save_img(fetcher, url, query, media_dir)
            if fname:
                return fname
    return ""


def _fetch_commons(query: str, media_dir, fetcher) -> str:
    api = ("https://commons.wikimedia.org/w/api.php?action=query&generator=search"
           "&gsrsearch={q}&gsrnamespace=6&gsrlimit=5&prop=imageinfo"
           "&iiprop=url&iiurlwidth=400&format=json")
    data = json.loads(fetcher(api.format(q=urllib.parse.quote(query))))
    pages = (data.get("query") or {}).get("pages") or {}
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        url = info.get("thumburl") or info.get("url", "")
        if url and (page.get("title", "").lower().endswith(
                (".jpg", ".jpeg", ".png", ".gif", ".webp"))):
            fname = _save_img(fetcher, url, query, media_dir)
            if fname:
                return fname
    return ""


def _http_fetch(url: str, binary: bool = False):
    req = urllib.request.Request(url, headers={"User-Agent": "mining-chassis/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    return data if binary else data.decode("utf-8", errors="replace")


def generate_card(word: str, dict_hits: list, registry, media_dir,
                  provider: str | None = None, fetcher=None,
                  tts_registry=None, sense: dict | None = None) -> dict:
    """Build the full field set for a self-mined note.

    ``sense`` (a {reading, gloss} dict) pins the chosen dictionary sense —
    the chooser flow passes it so ambiguous words never get guessed.
    """
    entry = sense or (dict_hits[0] if dict_hits else None)
    reading = entry["reading"] if entry else ""
    meaning = entry["gloss"] if entry else ""

    llm = {}
    llm_error = ""
    try:
        prov = registry.get(provider)
        llm = _parse_llm_json(prov.generate(
            LLM_PROMPT.format(word=word, entry=entry or "(no entry found)")))
    except Exception as exc:
        llm_error = str(exc)

    image = ""
    query = llm.get("image_query") or (meaning.split(";")[0].split("(")[0].strip() if meaning else "")
    if query:
        image = fetch_image(query, media_dir, fetcher=fetcher)

    audio = ""
    sentence_audio = ""
    if tts_registry is not None:
        from ..tts.engine import speak_to_media
        audio = speak_to_media(tts_registry, word, media_dir)
        if llm.get("sentence"):
            sentence_audio = speak_to_media(tts_registry, llm["sentence"], media_dir)

    fields = {
        "Expression": word,
        "Reading": reading,
        "Meaning": meaning or llm.get("sentence_en", ""),
        "Sentence": llm.get("sentence", ""),
        "SentenceEn": llm.get("sentence_en", ""),
        "Explanation": llm.get("explanation", ""),
        "Picture": f'<img src="{image}">' if image else "",
        "Audio": f"[sound:{audio}]" if audio else "",
        "SentenceAudio": f"[sound:{sentence_audio}]" if sentence_audio else "",
    }
    return {"fields": fields, "llm_used": bool(llm), "llm_error": llm_error,
            "image": image, "audio": audio, "sentence_audio": sentence_audio}
