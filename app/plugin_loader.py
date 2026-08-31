"""External plugin loader — drop-in extensibility for third parties.

A plugin is a folder under DATA_DIR/plugins/ containing plugin.py:

    plugins/
      my-plugin/
        plugin.py

plugin.py must define a register(ctx) function. ctx is a PluginContext
giving access to the app and the chassis internals:

    def register(ctx):
        @ctx.app.get("/api/myplugin/hello")
        def hello():
            return {"hi": "from my plugin"}

        ctx.on_note_added(lambda note_id, fields: print("mined!", note_id))

        ctx.add_ankiconnect_action("myAction", lambda params: {"ok": True})

Failures are isolated: a broken plugin logs its error and is skipped —
it can never take the chassis down.
"""
import importlib.util
import traceback
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class PluginContext:
    """Everything a plugin may touch. Passed to each plugin's register()."""
    app: object            # FastAPI instance — add routes freely
    conn: object           # chassis SQLite connection (notes, reviews, prefs)
    dict_conn: object      # dictionary SQLite connection
    registry: object       # LLM ProviderRegistry (register() custom providers)
    tts_registry: object   # TTSRegistry
    media_dir: Path
    data_dir: Path
    # hook lists (chassis calls these at the right moments)
    note_added_hooks: list = field(default_factory=list)
    ankiconnect_actions: dict = field(default_factory=dict)

    def on_note_added(self, fn):
        """fn(note_id: int, fields: dict) — called after any note is mined."""
        self.note_added_hooks.append(fn)

    def add_ankiconnect_action(self, name: str, fn):
        """Expose a new action on the AnkiConnect endpoint (POST /)."""
        self.ankiconnect_actions[name] = fn


def load_external_plugins(ctx: PluginContext) -> dict:
    """Scan data_dir/plugins/*/plugin.py, import and register each.

    Returns {plugin_name: 'ok' | 'error: ...'} for /healthz reporting.
    """
    results = {}
    plugins_dir = ctx.data_dir / "plugins"
    plugins_dir.mkdir(parents=True, exist_ok=True)
    for entry in sorted(plugins_dir.iterdir()):
        pfile = entry / "plugin.py"
        if not entry.is_dir() or not pfile.exists():
            continue
        name = entry.name
        try:
            spec = importlib.util.spec_from_file_location(
                f"chassis_plugin_{name}", pfile)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if not hasattr(mod, "register"):
                results[name] = "error: no register(ctx) function"
                continue
            mod.register(ctx)
            results[name] = "ok"
        except Exception as exc:
            traceback.print_exc()
            results[name] = f"error: {exc}"
    return results


def fire_note_added(ctx: PluginContext, note_id: int, fields: dict) -> None:
    """Run all note-added hooks; a failing hook never breaks mining."""
    for fn in ctx.note_added_hooks:
        try:
            fn(note_id, fields)
        except Exception:
            traceback.print_exc()
