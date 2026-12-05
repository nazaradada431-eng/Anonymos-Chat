import json

from aiogram import Router, F, Bot
from aiogram.types import Message
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder

import database as db
from config import ADMIN_ID
from handlers.menu_button import set_app_menu_button
from handlers.admin import handle_admin_action
from handlers.reporting import REPORT_REASONS, record_report

router = Router()


@router.message(Command("app"))
async def open_app(message: Message, bot: Bot):
    await set_app_menu_button(bot, message.chat.id)
    await message.answer("Кнопка Open рядом с полем ввода открывает приложение.")


@router.message(F.web_app_data)
async def handle_webapp_data(message: Message, bot: Bot):
    try:
        payload = json.loads(message.web_app_data.data)
    except (ValueError, AttributeError):
        await message.answer("Не удалось обработать данные от приложения.")
        return

    action = payload.get("action")
    user_id = message.from_user.id

    if isinstance(action, str) and action.startswith("admin_"):
        if user_id != ADMIN_ID:
            await message.answer("Доступ к панели модератора запрещён.")
            return
        await handle_admin_action(action, message, bot)
        return

    if user_id != ADMIN_ID and await db.is_banned(user_id):
        await message.answer("Доступ к чату ограничен модератором.")
        return

    if action == "register":
        gender = payload.get("gender")
        age = payload.get("age")
        if gender not in ("male", "female") or not isinstance(age, int) or not (13 <= age <= 99):
            await message.answer("Некорректные данные регистрации.")
            return
        await db.set_gender(user_id, gender)
        await db.set_age(user_id, age)
        await set_app_menu_button(bot, user_id, "menu")
        await message.answer("Регистрация завершена ✅")

    elif action == "find_partner":
        await _find_partner(message, bot)

    elif action == "cancel_search":
        await db.remove_from_queue(user_id)
        await db.set_status(user_id, "registered")
        await set_app_menu_button(bot, user_id, "menu")
        await message.answer("Поиск отменён.")

    elif action == "end_chat":
        await _end_chat(message, bot)

    elif action == "report_partner":
        reason = payload.get("reason")
        details = payload.get("details", "")
        if reason not in REPORT_REASONS or not isinstance(details, str) or len(details) > 700:
            await message.answer("Не получилось отправить жалобу. Проверь причину и попробуй ещё раз.")
            return
        if await record_report(user_id, reason, details, bot):
            await message.answer("Жалоба отправлена модератору. Диалог завершён.")
        else:
            await message.answer("Жалобу не удалось отправить: диалог уже завершён или жалоба уже отправлена.")

    else:
        await message.answer("Неизвестное действие.")


async def _find_partner(message: Message, bot: Bot):
    user_id = message.from_user.id
    user = await db.get_user(user_id)

    if not user or not user["gender"] or not user["age"]:
        await message.answer("Сначала заверши регистрацию в приложении.")
        return

    if user["status"] == "in_chat":
        await message.answer("Ты уже в диалоге!")
        return

    partner = await db.find_partner(user_id)

    if partner is None:
        await db.add_to_queue(user_id, user["gender"], user["age"])
        await db.set_status(user_id, "searching")
        await set_app_menu_button(bot, user_id, "search")
        await message.answer("🔎 Ищем собеседника...")
        return

    await db.remove_from_queue(partner["user_id"])
    dialog_id = await db.create_dialog(user_id, partner["user_id"])

    await db.set_status(user_id, "in_chat")
    await db.set_status(partner["user_id"], "in_chat")
    await db.set_current_dialog(user_id, dialog_id)
    await db.set_current_dialog(partner["user_id"], dialog_id)
    await set_app_menu_button(bot, user_id, "found")
    await set_app_menu_button(bot, partner["user_id"], "found")

    # Открываем Web App сразу на экране "собеседник найден" для обоих
    await message.answer(
        "✅ Собеседник найден! Нажми Open рядом с полем ввода, чтобы перейти в чат.",
    )
    await bot.send_message(
        partner["user_id"],
        "✅ Собеседник найден! Нажми Open рядом с полем ввода, чтобы перейти в чат.",
    )


async def _end_chat(message: Message, bot: Bot):
    user_id = message.from_user.id
    user = await db.get_user(user_id)

    if not user or user["status"] != "in_chat" or not user["current_dialog_id"]:
        await message.answer("У тебя нет активного диалога.")
        return

    dialog_id = user["current_dialog_id"]
    dialog = await db.get_dialog(dialog_id)
    partner_id = dialog["user2_id"] if dialog["user1_id"] == user_id else dialog["user1_id"]

    await db.end_dialog(dialog_id)
    await db.set_status(user_id, "registered")
    await db.set_status(partner_id, "registered")
    await db.set_current_dialog(user_id, None)
    await db.set_current_dialog(partner_id, None)
    await set_app_menu_button(bot, user_id, "menu")
    await set_app_menu_button(bot, partner_id, "menu")

    await message.answer("Диалог завершён.")
    await bot.send_message(partner_id, "Собеседник завершил диалог.")

