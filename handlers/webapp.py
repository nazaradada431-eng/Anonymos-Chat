import json

from aiogram import Router, F, Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from aiogram.filters import Command

import database as db
from config import ADMIN_ID
from handlers.menu_button import app_keyboard, app_url, is_app_allowed, use_default_menu_button
from handlers.admin import handle_admin_action
from handlers.reporting import REPORT_REASONS, record_report

router = Router()


@router.message(Command("app"))
async def open_app(message: Message, bot: Bot):
    if message.from_user.id != ADMIN_ID:
        await message.answer("Команда приложения доступна только администратору.")
        return
    await use_default_menu_button(bot, message.chat.id)
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(
                text="Открыть модераторскую панель",
                web_app=WebAppInfo(url=app_url(message.from_user.id, "admin")),
            )
        ]]
    )
    await message.answer("Открой модераторскую панель кнопкой ниже.", reply_markup=keyboard)


@router.message(F.web_app_data)
async def handle_webapp_data(message: Message, bot: Bot):
    try:
        payload = json.loads(message.web_app_data.data)
    except (ValueError, AttributeError):
        await message.answer("Не удалось обработать данные от приложения.")
        return

    action = payload.get("action")
    user_id = message.from_user.id

    if not is_app_allowed(user_id):
        await message.answer("Приложение доступно только пользователям из списка доступа.")
        return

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
        await message.answer("Регистрация завершена ✅", reply_markup=app_keyboard(user_id))

    elif action == "find_partner":
        await _find_partner(message, bot)

    elif action == "cancel_search":
        await db.remove_from_queue(user_id)
        await db.set_status(user_id, "registered")
        await message.answer("Поиск отменён.", reply_markup=app_keyboard(user_id))

    elif action == "end_chat":
        await _end_chat(message, bot)

    elif action == "find_new_partner":
        await _find_new_partner(message, bot)

    elif action == "report_partner":
        reason = payload.get("reason")
        details = payload.get("details", "")
        if reason not in REPORT_REASONS or not isinstance(details, str) or len(details) > 700:
            await message.answer("Не получилось отправить жалобу. Проверь причину и попробуй ещё раз.")
            return
        if await record_report(user_id, reason, details, bot):
            await message.answer(
                "Жалоба отправлена модератору. Диалог завершён.",
                reply_markup=app_keyboard(user_id),
            )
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

    outcome, partner_id, dialog_id = await db.enqueue_or_match(
        user_id, user["gender"], user["age"]
    )

    if outcome == "in_chat":
        await message.answer("Ты уже в диалоге!")
        return

    if outcome == "queued":
        await message.answer("🔎 Ищем собеседника...", reply_markup=app_keyboard(user_id, "search"))
        return

    await message.answer(
        "✅ Собеседник найден! Нажми Open, чтобы перейти к чату.",
        reply_markup=app_keyboard(user_id, "found"),
    )
    await bot.send_message(
        partner_id,
        "✅ Собеседник найден! Нажми Open, чтобы перейти к чату.",
        reply_markup=app_keyboard(partner_id, "found"),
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
    await message.answer("Диалог завершён.", reply_markup=app_keyboard(user_id))
    await bot.send_message(
        partner_id, "Собеседник завершил диалог.", reply_markup=app_keyboard(partner_id)
    )


async def _find_new_partner(message: Message, bot: Bot):
    user_id = message.from_user.id
    user = await db.get_user(user_id)

    if user and user["status"] == "in_chat" and user["current_dialog_id"]:
        dialog = await db.get_dialog(user["current_dialog_id"])
        if dialog and dialog["is_active"] and user_id in (dialog["user1_id"], dialog["user2_id"]):
            old_partner_id = (
                dialog["user2_id"] if dialog["user1_id"] == user_id else dialog["user1_id"]
            )
            await db.end_dialog(dialog["dialog_id"])
            for participant_id in (user_id, old_partner_id):
                await db.set_status(participant_id, "registered")
                await db.set_current_dialog(participant_id, None)
            try:
                await bot.send_message(
                    old_partner_id,
                    "Собеседник завершил диалог и ищет нового собеседника.",
                    reply_markup=app_keyboard(old_partner_id),
                )
            except Exception:
                pass
        else:
            await db.set_status(user_id, "registered")
            await db.set_current_dialog(user_id, None)

    await _find_partner(message, bot)

