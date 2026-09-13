"""Mining Chassis — an AnkiConnect-compatible, self-hosted language mining hub.

POST /            AnkiConnect JSON-RPC (Yomitan, asbplayer, mpvacious point here)
GET  /healthz     health check
GET  /api/lookup  dictionary lookup (JMdict)
POST /api/dig     LLM dig-deeper explanation via pluggable providers
POST /api/review  SRS grade submission
GET  /, /review, /settings   web UI
"""
import threading

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path

from . import ankiconnect, db as dbmod
from .config import DATA_DIR, DB_PATH, DICT_DB_PATH, MEDIA_DIR, PROVIDERS_YAML, HOST, PORT
from .plugin_loader import PluginContext, load_external_plugins, fire_note_added
from .plugins.dictionary import loader as dict_loader
from .plugins.dictionary import lookup as dict_lookup
from .plugins.explainer import llm as explainer
from .plugins.explainer.registry import ProviderRegistry
from .plugins.selfmine import generator as selfmine
from .plugins.srs import cardbuilder, scheduler
from .plugins.tts.engine import TTSRegistry, speak_to_media

BASE = Path(__file__).resolve().parent

app = FastAPI(title="Mining Chassis")

# AnkiConnect-compatible servers must allow cross-origin requests: Yomitan,
# asbplayer, and mpvacious all run as browser extensions (moz-extension:// or
# chrome-extension:// origins) and POST JSON-RPC here. Without CORS the browser
# blocks reading their responses — deck/model dropdowns come back empty even
# though the server is fine. Allow all origins (it's a local LAN service; the
# user already opts in by pointing tools at it).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")
app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")
templates = Jinja2Templates(directory=str(BASE / "templates"))

conn = dbmod.init_db(DB_PATH)
dict_conn = dict_loader.init_dict_db(DICT_DB_PATH)
registry = ProviderRegistry(PROVIDERS_YAML)
import yaml as _yaml
tts_registry = TTSRegistry(
    _yaml.safe_load(PROVIDERS_YAML.read_text(encoding="utf-8"))
    if PROVIDERS_YAML.exists() else None)
_dict_ready = dict_loader.is_loaded(dict_conn)

# external drop-in plugins (data/plugins/*/plugin.py)
plugin_ctx = PluginContext(app=app, conn=conn, dict_conn=dict_conn,
                           registry=registry, tts_registry=tts_registry,
                           media_dir=MEDIA_DIR, data_dir=DATA_DIR)
plugin_status = load_external_plugins(plugin_ctx)


def _load_dictionary_bg():
    global _dict_ready
    _dict_ready = dict_loader.ensure_dictionary(dict_conn, DATA_DIR)


if not _dict_ready:
    threading.Thread(target=_load_dictionary_bg, daemon=True).start()


def _prefs() -> dict:
    return {
        "theme": dbmod.get_pref(conn, "theme", "system"),
        "accent": dbmod.get_pref(conn, "accent", "#7c9070"),
        "density": dbmod.get_pref(conn, "density", "comfortable"),
        "study_order": dbmod.get_pref(conn, "study_order", scheduler.DEFAULT_ORDER),
    }


# ---------- AnkiConnect ----------

@app.post("/")
async def ankiconnect_endpoint(request: Request):
    body = await request.json()
    action = body.get("action", "")
    # plugin-provided actions take precedence over built-ins
    if action in plugin_ctx.ankiconnect_actions:
        try:
            result = plugin_ctx.ankiconnect_actions[action](body.get("params", {}) or {})
            return JSONResponse({"result": result})
        except Exception as exc:
            return JSONResponse({"result": None, "error": str(exc)})
    out = ankiconnect.handle(conn, body)
    if action in ("addNote", "addNotes") and out.get("error") is None:
        ids = out["result"] if isinstance(out["result"], list) else [out["result"]]
        for nid in ids:
            if nid:
                info = dbmod.notes_info(conn, [nid])
                fields = {k: v["value"] for k, v in info[0]["fields"].items()} if info else {}
                fire_note_added(plugin_ctx, nid, fields)
    return JSONResponse(out)


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    from fastapi.responses import Response
    # 1x1 transparent px — stops the 404 noise in logs
    import base64
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
    return Response(content=png, media_type="image/png")


@app.get("/healthz")
def health():
    return {"status": "ok", "service": "mining-chassis",
            "dictionary_loaded": _dict_ready, "providers": registry.names(),
            "plugins": plugin_status}


# ---------- API ----------

@app.get("/api/lookup")
def api_lookup(text: str):
    if not _dict_ready:
        return {"ready": False, "results": [],
                "note": "dictionary still downloading/indexing; try again shortly"}
    return {"ready": True, "results": dict_lookup.lookup(dict_conn, text)}


@app.post("/api/dig")
async def api_dig(request: Request):
    body = await request.json()
    text = body.get("text", "")
    sentence = body.get("sentence", "")
    provider = body.get("provider")
    entry = None
    if _dict_ready:
        hits = dict_lookup.lookup(dict_conn, text, limit=1)
        entry = hits[0] if hits else None
    try:
        return explainer.explain(registry, text, entry, sentence, provider)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)


@app.post("/api/review")
async def api_review(request: Request):
    body = await request.json()
    return scheduler.review(conn, int(body["note_id"]), int(body["grade"]))


@app.post("/api/tts")
async def api_tts(request: Request):
    """Synthesize any text to audio via the pluggable TTS providers."""
    body = await request.json()
    text = (body.get("text") or "").strip()
    if not text:
        return JSONResponse({"error": "text is required"}, status_code=400)
    fname = speak_to_media(tts_registry, text, MEDIA_DIR, provider=body.get("provider"))
    if not fname:
        return JSONResponse(
            {"error": f"tts failed (providers: {tts_registry.names()})"},
            status_code=502)
    return {"file": fname, "url": f"/media/{fname}"}


@app.get("/api/senses")
def api_senses(text: str):
    """Distinct dictionary senses for the chooser (空 → そら/から/あき)."""
    if not _dict_ready:
        return {"ready": False, "senses": []}
    return {"ready": True, "senses": dict_lookup.senses(dict_conn, text)}


@app.post("/api/selfmine")
async def api_selfmine(request: Request):
    """Turn a bare word into a fully fledged mined card."""
    body = await request.json()
    word = (body.get("word") or "").strip()
    if not word:
        return JSONResponse({"error": "word is required"}, status_code=400)
    sense = body.get("sense")
    hits = []
    if not sense and _dict_ready:
        hits = dict_lookup.lookup(dict_conn, word, limit=1)
    card = selfmine.generate_card(
        word, hits, registry, MEDIA_DIR, provider=body.get("provider"),
        tts_registry=tts_registry, sense=sense)
    try:
        nid = dbmod.add_note(conn, deck=body.get("deck", "SelfMined"),
                             model="Self Mine", fields=card["fields"],
                             tags=["selfmine"])
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    fire_note_added(plugin_ctx, nid, card["fields"])
    return {"note_id": nid, **card}


# ---------- Browse / manage API ----------

@app.get("/api/notes")
def api_notes(deck: str = "", q: str = ""):
    return {"notes": dbmod.list_notes(conn, deck=deck, q=q)}


@app.put("/api/notes/{nid}")
async def api_update_note(nid: int, request: Request):
    body = await request.json()
    fields = body.get("fields")
    deck = body.get("deck")
    tags = body.get("tags")
    if fields is not None and not isinstance(fields, dict):
        return JSONResponse({"error": "fields must be an object"}, status_code=400)
    if not dbmod.update_note(conn, nid, fields=fields, deck=deck, tags=tags):
        return JSONResponse({"error": "note not found"}, status_code=404)
    return {"ok": True}


@app.delete("/api/notes/{nid}")
def api_delete_note(nid: int):
    if not dbmod.delete_note(conn, nid):
        return JSONResponse({"error": "note not found"}, status_code=404)
    return {"ok": True}


@app.post("/api/decks")
async def api_add_deck(request: Request):
    body = await request.json()
    if not dbmod.add_deck(conn, body.get("name", "")):
        return JSONResponse({"error": "invalid deck name"}, status_code=400)
    return {"ok": True, "decks": dbmod.deck_names(conn)}


@app.put("/api/decks/{name}")
async def api_rename_deck(name: str, request: Request):
    body = await request.json()
    if not dbmod.rename_deck(conn, name, body.get("name", "")):
        return JSONResponse({"error": "could not rename deck"}, status_code=400)
    return {"ok": True, "decks": dbmod.deck_names(conn)}


@app.delete("/api/decks/{name}")
def api_delete_deck(name: str):
    if not dbmod.delete_deck(conn, name):
        return JSONResponse({"error": "cannot delete Default deck"}, status_code=400)
    return {"ok": True, "decks": dbmod.deck_names(conn)}


# ---------- UI ----------

@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {
        "prefs": _prefs(), "page": "home", "stats": scheduler.stats(conn),
        "deck_stats": [d for d in scheduler.deck_stats(conn) if d["total"]],
        "host": HOST, "port": PORT,
    })


@app.get("/review", response_class=HTMLResponse)
def review_page(request: Request, deck: str = ""):
    """One card at a time from the study queue.

    ?deck=<name> scopes the session to one category; empty = everything.
    Card order follows the study_order preference (see scheduler.ORDER_MODES).
    """
    deck = deck if deck in dbmod.deck_names(conn) else ""
    prefs = _prefs()
    due = scheduler.due_notes(conn, limit=1, deck=deck or None,
                              mode=prefs["study_order"])
    card = None
    remaining = 0
    intervals = {}
    if due:
        note = dbmod.notes_info(conn, [due[0]])
        if note:
            fields = {k: v["value"] for k, v in note[0]["fields"].items()}
            built = cardbuilder.build_card(fields)
            card = {"note_id": due[0], **built, "deck": note[0].get("deck", "")}
            intervals = scheduler.preview_intervals(conn, due[0])
        remaining = scheduler.stats(conn, deck or None)["due"]
    return templates.TemplateResponse(request, "review.html", {
        "prefs": prefs, "page": "review", "card": card,
        "remaining": remaining, "intervals": intervals,
        "deck": deck, "deck_stats": [d for d in scheduler.deck_stats(conn) if d["total"]],
    })


@app.get("/mine", response_class=HTMLResponse)
def mine_page(request: Request):
    return templates.TemplateResponse(request, "mine.html", {
        "prefs": _prefs(), "page": "mine",
    })


@app.get("/browse", response_class=HTMLResponse)
def browse_page(request: Request):
    return templates.TemplateResponse(request, "browse.html", {
        "prefs": _prefs(), "page": "browse",
        "decks": dbmod.deck_names(conn),
        "notes": dbmod.list_notes(conn),
    })


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    return templates.TemplateResponse(request, "help.html", {
        "prefs": _prefs(), "page": "help", "host": HOST, "port": PORT,
    })


@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    return templates.TemplateResponse(request, "settings.html", {
        "prefs": _prefs(), "page": "settings",
        "providers": registry.names(), "active_provider": registry.active_name,
        "plugins": plugin_status,
    })


@app.post("/settings")
async def settings_save(request: Request):
    form = await request.form()
    for key in ("theme", "accent", "density"):
        if form.get(key):
            dbmod.set_pref(conn, key, str(form[key]))
    order = form.get("study_order")
    if order in scheduler.ORDER_MODES:
        dbmod.set_pref(conn, "study_order", str(order))
    prov = form.get("provider")
    if prov and prov in registry.names():
        registry.set_active(str(prov))
    return RedirectResponse("/settings", status_code=303)


def main():
    import uvicorn
    uvicorn.run("app.main:app", host=HOST, port=PORT)


if __name__ == "__main__":
    main()
