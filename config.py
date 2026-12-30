import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
BOT_USERNAME = os.getenv("BOT_USERNAME", "").lstrip("@")
WEBAPP_URL = os.getenv("WEBAPP_URL", "")
DB_PATH = os.getenv("DB_PATH", "giveaways.db")
INIT_DATA_MAX_AGE = int(os.getenv("INIT_DATA_MAX_AGE", "3600"))
REQUIRED_CHAT_ID = os.getenv("REQUIRED_CHAT_ID", "").strip()
REQUIRED_CHAT_TITLE = os.getenv("REQUIRED_CHAT_TITLE", "").strip()
ANNOUNCE_CHAT_ID = os.getenv("ANNOUNCE_CHAT_ID", "").strip()
ANNOUNCE_CHAT_TITLE = os.getenv("ANNOUNCE_CHAT_TITLE", "").strip()

ADMIN_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}
