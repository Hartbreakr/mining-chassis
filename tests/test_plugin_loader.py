import pytest

from app.plugin_loader import PluginContext, load_external_plugins, fire_note_added


def make_ctx(tmp_path):
    return PluginContext(app=object(), conn=None, dict_conn=None,
                         registry=None, tts_registry=None,
                         media_dir=tmp_path, data_dir=tmp_path)


def write_plugin(tmp_path, name, code):
    pdir = tmp_path / "plugins" / name
    pdir.mkdir(parents=True)
    (pdir / "plugin.py").write_text(code, encoding="utf-8")


def test_loads_valid_plugin(tmp_path):
    write_plugin(tmp_path, "good", """
def register(ctx):
    ctx.add_ankiconnect_action("customAction", lambda p: {"got": p})
    ctx.on_note_added(lambda nid, fields: None)
""")
    ctx = make_ctx(tmp_path)
    status = load_external_plugins(ctx)
    assert status == {"good": "ok"}
    assert "customAction" in ctx.ankiconnect_actions
    assert ctx.ankiconnect_actions["customAction"]({"x": 1}) == {"got": {"x": 1}}
    assert len(ctx.note_added_hooks) == 1


def test_broken_plugin_isolated(tmp_path):
    write_plugin(tmp_path, "broken", "raise RuntimeError('boom at import')\n")
    write_plugin(tmp_path, "good", "def register(ctx): pass\n")
    ctx = make_ctx(tmp_path)
    status = load_external_plugins(ctx)
    assert status["good"] == "ok"
    assert status["broken"].startswith("error:")


def test_plugin_without_register(tmp_path):
    write_plugin(tmp_path, "noreg", "x = 1\n")
    status = load_external_plugins(make_ctx(tmp_path))
    assert "no register" in status["noreg"]


def test_note_added_hook_failure_isolated(tmp_path):
    ctx = make_ctx(tmp_path)
    calls = []
    ctx.on_note_added(lambda nid, f: (_ for _ in ()).throw(RuntimeError("bad hook")))
    ctx.on_note_added(lambda nid, f: calls.append(nid))
    fire_note_added(ctx, 42, {"Front": "x"})   # must not raise
    assert calls == [42]


def test_empty_plugins_dir(tmp_path):
    assert load_external_plugins(make_ctx(tmp_path)) == {}
