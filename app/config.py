"""Central configuration for the mining chassis."""
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("CHASSIS_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "chassis.db"
DICT_DB_PATH = DATA_DIR / "dictionary.db"
MEDIA_DIR = DATA_DIR / "media"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
PROVIDERS_YAML = DATA_DIR / "providers.yaml"

HOST = os.environ.get("CHASSIS_HOST", "127.0.0.1")
PORT = int(os.environ.get("CHASSIS_PORT", "8765"))
