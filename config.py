import os

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("Set the BOT_TOKEN environment variable before starting the bot.")


ADMIN_ID = 7129285706


MODERATION_MESSAGE_THRESHOLD = 6


WEBAPP_URL = os.getenv("WEBAPP_URL", "https://nazaradada431-eng.github.io/Anonymos-Chat/")

DB_PATH = "anon_bot.db"

SAFETY_NOTICE = (
    "👋 Добро пожаловать в анонимный чат!\n\n"
    "⚠️ Переписки могут проверяться модератором. При отправке жалобы он увидит её причину, описание, а также сможет открыть историю диалога.\n\n"
    "Отправка жалобы завершает текущий диалог. Не делись паролями и другими личными данными."
)

