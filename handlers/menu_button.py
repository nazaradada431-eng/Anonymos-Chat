from urllib.parse import urlencode

from aiogram import Bot
from aiogram.types import (
    KeyboardButton,
    MenuButtonCommands,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from config import ADMIN_ID, APP_ALLOWED_USER_IDS, APP_API_URL, WEBAPP_URL


BTN_FIND = "🔍 Найти собеседника"
BTN_NEXT = "➡️ Следующий собеседник"
BTN_REPORT = "🛡 Подать жалобу"
BTN_END = "⏹ Завершить диалог"
BTN_CANCEL = "✖ Отменить поиск"


def is_app_allowed(user_id: int) -> bool:
    return user_id in APP_ALLOWED_USER_IDS


def app_url(chat_id: int, screen: str = "menu") -> str:
    params = {"screen": screen}
    # Client-side access flags are intentionally omitted. The API validates
    # signed Telegram initData and enforces ADMIN_ID for every moderation route.
    if APP_API_URL:
        params["api"] = APP_API_URL
    if chat_id == ADMIN_ID:
        params["mode"] = "admin"
    return f"{WEBAPP_URL}?{urlencode(params)}"


def app_keyboard(chat_id: int, screen: str = "menu") -> ReplyKeyboardMarkup:
    """Show bot actions to everyone, with the moderator app button for admin only."""
    actions = [
        KeyboardButton(text=BTN_FIND),
        KeyboardButton(text=BTN_NEXT),
        KeyboardButton(text=BTN_REPORT),
        KeyboardButton(text=BTN_END),
        KeyboardButton(text=BTN_CANCEL),
    ]
    rows = []
    if chat_id == ADMIN_ID:
        rows.append([
            KeyboardButton(
                text="🛡 Открыть админ-панель",
                web_app=WebAppInfo(url=app_url(chat_id, "admin")),
            )
        ])
    rows.extend([[actions[0]], [actions[1], actions[3]], [actions[2], actions[4]]])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Выбери действие",
    )


async def use_default_menu_button(bot: Bot, chat_id: int) -> None:
    """Keep Telegram's left-side menu button as the standard commands menu."""
    await bot.set_chat_menu_button(chat_id=chat_id, menu_button=MenuButtonCommands())


async def set_default_menu_button(bot: Bot) -> None:
    """Clear any old per-chat Web App button for the administrator on startup."""
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    await bot.set_chat_menu_button(chat_id=ADMIN_ID, menu_button=MenuButtonCommands())
