from aiogram import Bot
from aiogram.types import (
    KeyboardButton,
    MenuButtonCommands,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from config import ADMIN_ID, WEBAPP_URL


def app_keyboard(chat_id: int, screen: str = "menu") -> ReplyKeyboardMarkup:
    """A Web App reply-keyboard button can send data back to the bot."""
    query = f"screen={screen}&launch=keyboard"
    if chat_id == ADMIN_ID:
        query += "&mode=admin"

    button = KeyboardButton(
        text="Open",
        web_app=WebAppInfo(url=f"{WEBAPP_URL}?{query}"),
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

