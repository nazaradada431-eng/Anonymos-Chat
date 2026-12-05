from urllib.parse import urlencode

from aiogram import Bot
from aiogram.types import (
    MenuButtonCommands,
    MenuButtonWebApp,
    ReplyKeyboardRemove,
    WebAppInfo,
)

from config import ADMIN_ID, APP_ALLOWED_USER_IDS, APP_API_URL, WEBAPP_URL


def is_app_allowed(user_id: int) -> bool:
    return user_id in APP_ALLOWED_USER_IDS


def app_keyboard(chat_id: int, screen: str = "menu") -> ReplyKeyboardRemove:
    """Keep the Open reply-keyboard button hidden; controls are in the bot UI."""
    return ReplyKeyboardRemove()


def _app_url(chat_id: int, screen: str = "menu") -> str:
    params = {
        "screen": screen,
        "access": "1",
        "allowed_user": str(chat_id),
    }
    if APP_API_URL:
        params["api"] = APP_API_URL
    if chat_id == ADMIN_ID:
        params["mode"] = "admin"
    return f"{WEBAPP_URL}?{urlencode(params)}"


async def use_default_menu_button(bot: Bot, chat_id: int) -> None:
    """Show the Web App menu button only to the administrator."""
    if chat_id == ADMIN_ID:
        menu_button = MenuButtonWebApp(
            text="Open",
            web_app=WebAppInfo(url=_app_url(chat_id)),
        )
    else:
        menu_button = MenuButtonCommands()
    await bot.set_chat_menu_button(chat_id=chat_id, menu_button=menu_button)


async def set_default_menu_button(bot: Bot) -> None:
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
