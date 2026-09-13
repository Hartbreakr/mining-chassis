"""AnkiConnect-compatible JSON-RPC dispatch (v6 subset used by Yomitan & friends)."""
import base64
import json

from . import db as dbmod
from .config import MEDIA_DIR

API_VERSION = 6


def _can_add(conn, note: dict) -> bool:
    """Duplicate check: same first-field value in the same deck = duplicate."""
    fields = note.get("fields", {})
    if not fields or not any(v for v in fields.values()):
        return False
    first_val = next(iter(fields.values()))
    for existing in dbmod.find_notes(conn, f"deck:{note.get('deckName', 'Default')}"):
        evals = list(existing["fields"].values())
        if evals and evals[0] == first_val:
            if not note.get("options", {}).get("allowDuplicate", False):
                return False
    return True


def _store_media(filename: str, data_b64: str) -> str:
    safe = filename.replace("/", "_").replace("\\", "_").replace("..", "_")
    path = MEDIA_DIR / safe
    path.write_bytes(base64.b64decode(data_b64))
    return safe


def _add_note(conn, params: dict):
    note = params["note"]
    if not _can_add(conn, note):
        raise ValueError("cannot create note because it is a duplicate")
    # store any embedded media (base64 'data' only; url fetch is out of scope)
    for kind in ("audio", "video", "picture"):
        items = note.get(kind) or []
        if isinstance(items, dict):
            items = [items]
        for item in items:
            if item.get("data") and item.get("filename"):
                fname = _store_media(item["filename"], item["data"])
                for field in item.get("fields", []):
                    if field in note["fields"]:
                        tag = "[sound:%s]" % fname if kind == "audio" else '<img src="%s">' % fname
                        note["fields"][field] = (note["fields"][field] or "") + tag
    return dbmod.add_note(
        conn,
        deck=note.get("deckName", "Default"),
        model=note.get("modelName", "Basic"),
        fields=note["fields"],
        tags=note.get("tags", []),
    )


def build_handlers(conn):
    handlers = {
        "version": lambda p: API_VERSION,
        "apiReflect": lambda p: _api_reflect(),
        "deckNames": lambda p: dbmod.deck_names(conn),
        "deckNamesAndIds": lambda p: {n: i for i, n in enumerate(dbmod.deck_names(conn))},
        "modelNames": lambda p: dbmod.model_names(conn),
        "modelFieldNames": lambda p: dbmod.model_field_names(conn, p.get("modelName", "")),
        "createDeck": lambda p: dbmod.add_deck(conn, p.get("deck", "")) or "ok",
        "getDecks": lambda p: dbmod.deck_names(conn),
        "changeDeck": lambda p: None,
        "addNote": lambda p: _add_note(conn, p),
        "addNotes": lambda p: [
            _try(lambda n=n: _add_note(conn, {"note": n})) for n in p.get("notes", [])
        ],
        "canAddNotes": lambda p: [_can_add(conn, n) for n in p.get("notes", [])],
        "canAddNotesWithErrorDetail": lambda p: [
            {"canAdd": _can_add(conn, n)}
            | ({} if _can_add(conn, n) else {"error": "cannot create note because it is a duplicate"})
            for n in p.get("notes", [])
        ],
        "findNotes": lambda p: [n["id"] for n in dbmod.find_notes(conn, p.get("query", ""))],
        "notesInfo": lambda p: dbmod.notes_info(conn, p.get("notes", [])),
        "storeMediaFile": lambda p: _store_media(p["filename"], p.get("data", "")),
        "requestPermission": lambda p: {
            "permission": "granted", "requireApikey": False, "version": API_VERSION,
        },
    }
    return handlers


def _api_reflect():
    """Advertise supported actions (AnkiConnect's apiReflect), which Yomitan /
    asbplayer may probe to confirm the server is usable before enabling decks/models."""
    return {
        "scopes": ["actions"],
        "actions": [
            "version", "apiReflect", "deckNames", "deckNamesAndIds", "getDecks",
            "createDeck", "changeDeck", "modelNames", "modelFieldNames",
            "addNote", "addNotes", "canAddNotes", "canAddNotesWithErrorDetail",
            "findNotes", "notesInfo", "storeMediaFile", "requestPermission", "multi",
        ],
    }


def _try(fn):
    try:
        return fn()
    except Exception:
        return None


def handle(conn, body: dict) -> dict:
    action = body.get("action", "")
    params = body.get("params", {}) or {}
    handlers = build_handlers(conn)

    if action == "multi":
        results = []
        for sub in params.get("actions", []):
            results.append(handle(conn, sub))
        return {"result": results}

    if action not in handlers:
        return {"result": None, "error": f"unsupported action: {action}"}
    try:
        # Real AnkiConnect OMITS the "error" key on success. Yomitan throws on
        # ANY response containing an "error" key — even {"error": null} — so we
        # must not include it here, or Yomitan shows "Anki error: null" forever.
        return {"result": handlers[action](params)}
    except Exception as exc:
        return {"result": None, "error": str(exc)}
