from aiogram import Bot
from aiogram.types import (
    KeyboardButton,
    MenuButtonCommands,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)
from urllib.parse import urlencode

from config import ADMIN_ID, APP_ALLOWED_USER_IDS, APP_API_URL, WEBAPP_URL


def is_app_allowed(user_id: int) -> bool:
    return user_id in APP_ALLOWED_USER_IDS


def app_keyboard(chat_id: int, screen: str = "menu") -> ReplyKeyboardMarkup | ReplyKeyboardRemove:
    """A Web App reply-keyboard button can send data back to the bot."""
    if not is_app_allowed(chat_id):
        return ReplyKeyboardRemove()

    params = {
        "screen": screen,
        "launch": "keyboard",
        "access": "1",
        "allowed_user": str(chat_id),
    }
    if APP_API_URL:
        params["api"] = APP_API_URL
    if chat_id == ADMIN_ID:
        params["mode"] = "admin"

    button = KeyboardButton(
        text="Open",
        web_app=WebAppInfo(url=f"{WEBAPP_URL}?{urlencode(params)}"),
    )
    return ReplyKeyboardMarkup(
        keyboard=[[button]],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Нажми Open, чтобы открыть приложение",
    )


async def use_default_menu_button(bot: Bot, chat_id: int) -> None:
    """Restore Telegram's command menu; app actions use the keyboard button."""
    await bot.set_chat_menu_button(
        chat_id=chat_id,
        menu_button=MenuButtonCommands(),
    )


async def set_default_menu_button(bot: Bot) -> None:
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())

