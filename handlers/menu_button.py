from aiogram import Bot
from aiogram.types import MenuButtonWebApp, WebAppInfo

from config import ADMIN_ID, WEBAPP_URL


async def set_app_menu_button(bot: Bot, chat_id: int, screen: str = "menu") -> None:
    """Set the persistent Open button beside the message composer."""
    query = f"screen={screen}"
    if chat_id == ADMIN_ID:
        query += "&mode=admin"

    await bot.set_chat_menu_button(
        chat_id=chat_id,
        menu_button=_menu_button(query),
    )


async def set_default_app_menu_button(bot: Bot) -> None:
    await bot.set_chat_menu_button(menu_button=_menu_button("screen=menu"))


def _menu_button(query: str) -> MenuButtonWebApp:
    return MenuButtonWebApp(
        text="Open",
        web_app=WebAppInfo(url=f"{WEBAPP_URL}?{query}"),
    )

