import os

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("Set the BOT_TOKEN environment variable before starting the bot.")


ADMIN_ID = int(os.getenv("ADMIN_ID") or "7129285706")

# IDs allowed to open the Web App. The administrator is always included.
_app_allowed_ids = {ADMIN_ID}
for _raw_user_id in os.getenv("APP_ALLOWED_USER_IDS", "").split(","):
    try:
        if _raw_user_id.strip():
            _app_allowed_ids.add(int(_raw_user_id.strip()))
    except ValueError:
        raise RuntimeError("APP_ALLOWED_USER_IDS must contain comma-separated Telegram user IDs.")
APP_ALLOWED_USER_IDS = frozenset(_app_allowed_ids)


MODERATION_MESSAGE_THRESHOLD = 6


WEBAPP_URL = os.getenv("WEBAPP_URL", "https://nazaradada431-eng.github.io/Anonymos-Chat/")
APP_API_URL = (os.getenv("APP_API_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")

DB_PATH = "anon_bot.db"

SAFETY_NOTICE = (
    "👋 Добро пожаловать в анонимный чат!\n\n"
    "⚠️ Переписки могут проверяться модератором. При отправке жалобы он увидит её причину, описание, а также сможет открыть историю диалога.\n\n"
    "Отправка жалобы завершает текущий диалог. Не делись паролями и другими личными данными."
)

