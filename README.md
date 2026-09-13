# 🗼 Mining Chassis

> **Your personal language-mining hub.** Watch or read real Japanese, highlight a
> word, and the card — sentence, reading, meaning, picture, and audio — builds
> itself. Self-hosted, open source, and yours alone.

![MIT License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.10+-blue)
![Docker](https://img.shields.io/badge/docker-ready-2496ED)
![Tests](https://img.shields.io/badge/tests-69%20passing-brightgreen)
![Self-hosted](https://img.shields.io/badge/self--hosted-100%25-6a5acd)

---

## ✨ What it does

It speaks the **AnkiConnect** protocol on port 8765, so **Yomitan, asbplayer, and
mpvacious** all work with it as a drop-in Anki replacement — zero changes to
those tools. Mined cards land in a built-in SRS with a calm, customizable web
UI.

```
Yomitan / asbplayer / mpvacious
        │  (AnkiConnect JSON-RPC, port 8765)
        ▼
   MINING CHASSIS
   ├─ 📖 Dictionary  — JMdict (EDRDG, CC BY-SA 4.0), /api/lookup, /api/senses
   ├─ ⚡ Self-mine   — type a word → full card (sense chooser, LLM sentence
   │                   + explanation, CC-licensed picture, TTS audio) at /mine
   ├─ 🔍 Dig deeper  — pluggable LLM providers, /api/dig
   ├─ 🔊 TTS         — pluggable engines (edge-tts default), /api/tts
   ├─ 🧠 SRS         — SM-2 scheduler + web review UI at /review
   └─ 🎨 Settings    — theme, accent, density, provider at /settings
```

### 🌟 Why you'll like it

- **🔌 One protocol, every tool** — anything that already works with Anki just works here.
- **⚡ Mine from a single word** — no context needed. Type it, get a full card with sentence, explanation, a CC-licensed picture, and native-sounding Japanese audio.
- **🎯 Smart sense chooser** — ambiguous words (空 = そら *sky* / から *empty*) make you pick, so you never learn the wrong one.
- **🧠 Spaced repetition built in** — SM-2 scheduling, Anki-style, no separate app.
- **🎯 Study by category** — every deck is a category with its own due count; study just Kanji, just Verbs, or everything, with shuffle / interleave / oldest-first ordering.
- **🗂️ Browse & manage** — search every card, edit any field, delete, and organize into decks (create / rename / delete / move).
- **🎨 Calm by design** — clean dashboard, dark mode, your own accent color, focus mode for undistracted reviews.
- **🔓 Bring your own model** — any LLM (local Ollama, Hermes, OpenRouter, a random CLI) and any TTS engine. Never vendor-locked.
- **🧩 Pluginable** — drop a folder in and add features without touching the code.
- **🪶 Self-hosted & private** — everything lives in one `data/` folder. No accounts, no cloud.

---

## 🚀 Quickstart

### 🐳 Docker (any OS)
```bash
docker compose up -d
# open http://localhost:8765
```

### 💻 Bare metal (Windows / Linux / macOS)
```bash
pip install .          # or: uv pip install .
mining-chassis         # serves on http://127.0.0.1:8765
```

Dev mode:
```bash
uvicorn app.main:app --port 8765 --reload
pytest tests/ -v
```

---

## 🧭 Hook up your mining tools

In Yomitan (or asbplayer / mpvacious / anything AnkiConnect-aware), set the
AnkiConnect server URL to `http://127.0.0.1:8765` (or your server's LAN
address). Mine as usual — cards appear in the chassis. Review at `/review`.

> 📝 On first boot the chassis downloads and indexes JMdict in the background
> (~60 MB); `/api/lookup` reports `ready: false` until indexing finishes.

---

## 🤖 LLM providers (dig deeper)

Providers live in `data/providers.yaml`. Any model, local or remote:

```yaml
active: local
providers:
  local:                       # 🏠 local Ollama
    type: ollama
    model: qwen2.5:3b
  hermes:                      # 🧑‍🏫 Hermes Agent one-shot (personalized tutor)
    type: hermes
  openrouter:                  # ☁️ any OpenAI-compatible endpoint
    type: openai_compat
    base_url: https://openrouter.ai/api/v1
    model: qwen/qwen3-32b
    api_key: YOUR_KEY
  anything:                    # 🪄 any CLI as a provider (escape hatch)
    type: command
    cmd: ["mytool", "--prompt", "{prompt}"]
```

Switch the active provider in the UI (`/settings`) or the file. Then:

```bash
curl -X POST localhost:8765/api/dig -H 'Content-Type: application/json' \
  -d '{"text": "猫が好き", "sentence": "私は猫が好きです。"}'
```

---

## 🔊 TTS providers

Same open pattern as LLM providers, in `providers.yaml`:

```yaml
tts_active: edge
tts_providers:
  edge:            # 🗣️ default — free MS neural voices, no key (ja-JP-NanamiNeural)
    type: command
    cmd: [null, -m, edge_tts, --voice, ja-JP-NanamiNeural,
          --text, "{text}", --write-media, "{out}"]
  # any CLI with {text} and {out} placeholders works (piper, say, ...)
```

---

## 🔌 API surface

| Route | What |
|---|---|
| `POST /` | AnkiConnect JSON-RPC (v6 subset: addNote, findNotes, multi, ...) |
| `GET /healthz` | health + dictionary/provider/plugin status |
| `GET /api/lookup?text=猫` | JMdict lookup |
| `GET /api/senses?text=空` | distinct readings for the sense chooser |
| `POST /api/selfmine` | word → complete card (sense, sentence, image, audio) |
| `POST /api/dig` | LLM nuance explanation |
| `POST /api/tts` | text → speech (pluggable engines, edge-tts default) |
| `POST /api/review` | SRS grade (0 again / 1 good / 2 easy) |
| `/`, `/mine`, `/browse`, `/review`, `/settings`, `/help` | web UI + full user guide |

---

## ⚙️ Environment

| Var | Default | |
|---|---|---|
| `CHASSIS_HOST` | `127.0.0.1` | bind address (`0.0.0.0` in Docker) |
| `CHASSIS_PORT` | `8765` | AnkiConnect's standard port |
| `CHASSIS_DATA_DIR` | `./data` | SQLite DBs, media, providers.yaml |

---

## 🧩 Writing your own plugin

The chassis scans `data/plugins/*/plugin.py` at startup. A plugin is one
folder with one file exposing `register(ctx)`:

```python
# data/plugins/hello/plugin.py
def register(ctx):
    @ctx.app.get("/api/hello")          # ➕ add any FastAPI route
    def hello():
        return {"hi": "world"}

    ctx.on_note_added(                   # 🔔 react to every mined card
        lambda note_id, fields: print("mined:", fields.get("Expression")))

    ctx.add_ankiconnect_action(          # 🔌 extend the AnkiConnect protocol
        "myAction", lambda params: {"ok": True})
```

`ctx` also exposes `conn` (notes/reviews SQLite), `dict_conn` (JMdict),
`registry` (LLM providers — `ctx.registry.register(MyProvider())`),
`tts_registry`, `media_dir`, and `data_dir`. Broken plugins are isolated:
they log an error, show in `/healthz` under `plugins`, and never take the
chassis down. See `examples/plugins/streak/` for a working streak counter. 🔥

---

## 🗂️ Where your data lives

Everything in one folder, `data/`:

| Path | What |
|---|---|
| `chassis.db` | your cards, review history, preferences |
| `dictionary.db` / `JMdict_e.gz` | the dictionary (auto-downloaded) |
| `media/` | every picture & audio on your cards |
| `providers.yaml` | LLM + TTS config |
| `plugins/` | your plugins |

Back up = copy that folder. Move machines = move that folder. Simple. 🔒

---

## 📜 License

- **Code:** MIT — use it, change it, ship it, sell it. Just keep the notice.
- **Dictionary data:** from [JMdict](https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project),
  property of the Electronic Dictionary Research and Development Group, used
  under the [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) licence.

---

*Made for people who mine sentences, not vocab lists. 頑張ってね！ 💪*
