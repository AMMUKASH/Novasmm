import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv(
    "BOT_TOKEN",
    "9143294780:AAFDhUdiVN-5yAjlVIyvNOh3GSyzoUx-Zsw",
).strip()

BOT_USERNAME: str = os.getenv("BOT_USERNAME", "NovaSmmPanalbot").lstrip("@").strip()
UPDATE_CHANNEL: str = os.getenv("UPDATE_CHANNEL", "https://t.me/NovaBot_Update").strip()
UPDATE_CHANNEL_USERNAME: str = os.getenv("UPDATE_CHANNEL_USERNAME", "NovaBot_Update").lstrip("@").strip()
SUPPORT_CHAT: str = os.getenv("SUPPORT_CHAT", "https://t.me/+C7gu3hgdX3ljNTZh").strip()
OWNER_USERNAME: str = os.getenv("OWNER_USERNAME", "@CoderNova").strip()
OWNER_ID: int = int(os.getenv("OWNER_ID", "8724182918"))

START_IMAGE_URL: str = os.getenv(
    "START_IMAGE_URL",
    "https://files.catbox.moe/yu0yhe.jpg",
).strip()

LOG_CHANNEL_ID: int = int(os.getenv("LOG_CHANNEL_ID", "-1003941797782"))

DEFAULT_QUANTITY: int = int(os.getenv("DEFAULT_QUANTITY", "100"))
MAX_FREE_QUANTITY: int = int(os.getenv("MAX_FREE_QUANTITY", "500"))
COOLDOWN_SECONDS: int = int(os.getenv("COOLDOWN_SECONDS", "60"))

EXTRA_ADMINS: set[int] = {
    int(uid.strip())
    for uid in os.getenv("ADMIN_IDS", "").split(",")
    if uid.strip().isdigit()
}
ADMIN_IDS: set[int] = {OWNER_ID, *EXTRA_ADMINS}
