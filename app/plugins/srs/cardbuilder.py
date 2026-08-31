"""Auto-format a mined note into a review card (front/back HTML)."""
import html
import re

# fields commonly produced by Yomitan/mining templates, in priority order
SENTENCE_KEYS = ("Sentence", "SentenceFurigana", "Expression sentence", "Context")
TARGET_KEYS = ("Expression", "Word", "Front", "Target")
READING_KEYS = ("Reading", "ExpressionReading", "Furigana")
MEANING_KEYS = ("Meaning", "Glossary", "Definition", "Back")
AUDIO_KEYS = ("Audio", "SentenceAudio", "ExpressionAudio")


def _pick(fields: dict, keys) -> str:
    for k in keys:
        if fields.get(k):
            return str(fields[k])
    return ""


def _audio_src(value: str) -> str:
    m = re.search(r"\[sound:([^\]]+)\]", value)
    return m.group(1) if m else ""


def _all_audio(fields: dict) -> list[str]:
    """Every distinct [sound:...] across audio fields, in key order."""
    out = []
    for k in AUDIO_KEYS:
        src = _audio_src(str(fields.get(k, "")))
        if src and src not in out:
            out.append(src)
    return out


def build_card(fields: dict) -> dict:
    sentence = _pick(fields, SENTENCE_KEYS)
    target = _pick(fields, TARGET_KEYS)
    reading = _pick(fields, READING_KEYS)
    meaning = _pick(fields, MEANING_KEYS)
    audios = _all_audio(fields)

    if sentence and target and target in sentence:
        front_html = html.escape(sentence).replace(
            html.escape(target), f'<b class="target">{html.escape(target)}</b>')
    else:
        front_html = f'<b class="target">{html.escape(target or sentence or "?")}</b>'

    back_parts = []
    if reading:
        back_parts.append(f'<div class="reading">{html.escape(reading)}</div>')
    if meaning:
        back_parts.append(f'<div class="meaning">{html.escape(meaning)}</div>')
    if fields.get("SentenceEn"):
        back_parts.append(f'<div class="meaning quiet">{html.escape(str(fields["SentenceEn"]))}</div>')
    if fields.get("Explanation"):
        back_parts.append(f'<div class="explanation">{html.escape(str(fields["Explanation"]))}</div>')
    pic = fields.get("Picture", "")
    m_pic = re.search(r'src="([^"]+)"', str(pic))
    if m_pic:
        back_parts.append(f'<img class="card-pic" src="/media/{html.escape(m_pic.group(1))}">')
    audio_labels = {0: "word", 1: "sentence"}
    if audios:
        buttons = "".join(
            f'<button type="button" class="audio-btn" data-audio="/media/{html.escape(a)}">'
            f'&#9654; {audio_labels.get(i, "audio " + str(i + 1))}</button>'
            for i, a in enumerate(audios))
        back_parts.append(f'<div class="audio-row">{buttons}</div>')

    return {"front": front_html, "back": "\n".join(back_parts) or "<i>(no details)</i>"}
