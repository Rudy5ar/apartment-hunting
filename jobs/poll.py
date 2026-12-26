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


@schedule(cron="*/15 * * * *", name="poll-listings", regions=["fra1"])
def poll_listings() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in Vercel env vars")
    cfg = load_config(str(ROOT / "config.yaml"))
    store = make_store()
    poll_once(cfg, store, token, chat_id)
