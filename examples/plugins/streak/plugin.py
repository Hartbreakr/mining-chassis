"""Example chassis plugin: mining streak tracker.

Copy this folder to data/plugins/streak/ and restart the chassis.
Adds GET /api/streak and counts every mined card per day.
"""
import json
import time


def register(ctx):
    stats_file = ctx.data_dir / "streak.json"

    def _load():
        try:
            return json.loads(stats_file.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def on_mined(note_id, fields):
        data = _load()
        day = time.strftime("%Y-%m-%d")
        data[day] = data.get(day, 0) + 1
        stats_file.write_text(json.dumps(data), encoding="utf-8")

    ctx.on_note_added(on_mined)

    @ctx.app.get("/api/streak")
    def streak():
        data = _load()
        days = sorted(data)
        # consecutive-day streak ending today/yesterday
        streak_len = 0
        probe = time.time()
        while time.strftime("%Y-%m-%d", time.localtime(probe)) in data:
            streak_len += 1
            probe -= 86400
        return {"days": data, "streak": streak_len,
                "today": data.get(time.strftime("%Y-%m-%d"), 0)}
