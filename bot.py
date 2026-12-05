import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN
from database import init_db
from handlers import registration, search, chat, moderation, reporting, admin, webapp
from handlers.menu_button import set_default_menu_button
from api import start_api_server


async def main():
    logging.basicConfig(level=logging.INFO)

    await init_db()

    bot = Bot(token=BOT_TOKEN)
    await set_default_menu_button(bot)
    api_runner = await start_api_server(bot)
    dp = Dispatcher(storage=MemoryStorage())

    # Порядок важен: webapp (F.web_app_data) и callback-роутеры — раньше,
    # chat.relay_message — последним, т.к. он ловит "любые" сообщения
    # и не должен перехватывать то, что обрабатывают другие.
    dp.include_router(registration.router)
    dp.include_router(search.router)
    dp.include_router(moderation.router)
    dp.include_router(reporting.router)
    dp.include_router(admin.router)
    dp.include_router(webapp.router)
    dp.include_router(chat.router)

    try:
        await dp.start_polling(bot)
    finally:
        await api_runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

