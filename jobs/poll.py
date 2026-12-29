import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from vercel.schedules import schedule

from hunter.__main__ import poll_once
from hunter.config import load_config
from hunter.store import make_store

log = logging.getLogger("hunter.schedule")

PROFILES = [
    ("svetlana", "config.yaml", "hunter-state.json", "TELEGRAM_CHAT_ID"),
    ("petar", "config.petar.yaml", "hunter-state-petar.json", "DEV_TELEGRAM_CHAT_ID"),
]


@schedule(cron="*/15 * * * *", name="poll-listings", regions=["fra1"])
def poll_listings() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN in Vercel env vars")

    for name, config_file, blob_name, chat_env in PROFILES:
        config_path = ROOT / config_file
        chat_id = os.environ.get(chat_env, "")
        if not config_path.exists() or not chat_id:
            continue
        try:
            cfg = load_config(str(config_path))
            store = make_store(blob_name=blob_name, local_path=f"data/{name}.db")
            poll_once(cfg, store, token, chat_id)
        except Exception:
            log.exception("profile %s poll failed", name)
