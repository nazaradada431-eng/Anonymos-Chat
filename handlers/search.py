from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

import database as db
from config import ADMIN_ID
from handlers.menu_button import BTN_CANCEL, BTN_END, BTN_FIND, BTN_NEXT, app_keyboard

router = Router()


def chat_menu_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="🛡 Пожаловаться", callback_data="report_user")
    kb.button(text="❌ Завершить диалог", callback_data="end_chat")
    kb.button(text="🔄 Найти нового", callback_data="find_new_partner")
    kb.adjust(1)
    return kb.as_markup()


def search_cancel_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="🚫 Отменить поиск", callback_data="cancel_search")
    return kb.as_markup()


@router.message(F.text == BTN_FIND)
async def find_partner_from_menu(message, bot: Bot):
    user_id = message.from_user.id
    if user_id != ADMIN_ID and await db.is_banned(user_id):
        await message.answer("Доступ к чату ограничен модератором.")
        return
    user = await db.get_user(user_id)
    if not user or not user["gender"] or not user["age"]:
        await message.answer("Сначала пройди регистрацию: /start")
        return
    if user["status"] == "in_chat":
        await message.answer("Ты уже в диалоге.", reply_markup=app_keyboard(user_id))
        return
    outcome, partner_id, _dialog_id = await db.enqueue_or_match(
        user_id, user["gender"], user["age"]
    )
    if outcome == "in_chat":
        await message.answer("Ты уже в диалоге.", reply_markup=app_keyboard(user_id))
    elif outcome == "queued":
        await message.answer("🔎 Ищем собеседника. Нажми «Отменить поиск», чтобы остановить.", reply_markup=app_keyboard(user_id))
    else:
        text = "✅ Собеседник найден! Можешь сразу писать сообщение."
        await message.answer(text, reply_markup=app_keyboard(user_id))
        await bot.send_message(partner_id, text, reply_markup=app_keyboard(partner_id))


@router.message(F.text == BTN_CANCEL)
async def cancel_search_from_menu(message):
    user_id = message.from_user.id
    user = await db.get_user(user_id)
    if not user or user["status"] != "searching":
        await message.answer("Сейчас нет активного поиска.", reply_markup=app_keyboard(user_id))
        return
    await db.remove_from_queue(user_id)
    await db.set_status(user_id, "registered")
    await message.answer("Поиск отменён.", reply_markup=app_keyboard(user_id))


@router.message(F.text == BTN_NEXT)
async def find_next_from_menu(message, bot: Bot):
    user_id = message.from_user.id
    if user_id != ADMIN_ID and await db.is_banned(user_id):
        await message.answer("Доступ к чату ограничен модератором.")
        return
    user = await db.get_user(user_id)
    if not user or not user["gender"] or not user["age"]:
        await message.answer("Сначала пройди регистрацию: /start")
        return
    if user["status"] == "in_chat" and user["current_dialog_id"]:
        dialog = await db.get_dialog(user["current_dialog_id"])
        if dialog and dialog["is_active"]:
            partner_id = dialog["user2_id"] if dialog["user1_id"] == user_id else dialog["user1_id"]
            await db.end_dialog(dialog["dialog_id"])
            for participant_id in (user_id, partner_id):
                await db.set_status(participant_id, "registered")
                await db.set_current_dialog(participant_id, None)
            try:
                await bot.send_message(
                    partner_id, "Собеседник завершил диалог и ищет нового.",
                    reply_markup=app_keyboard(partner_id),
                )
            except Exception:
                pass
    user = await db.get_user(user_id)
    outcome, partner_id, _dialog_id = await db.enqueue_or_match(
        user_id, user["gender"], user["age"]
    )
    if outcome == "in_chat":
        await message.answer("Не удалось начать поиск: сначала заверши текущий диалог.")
    elif outcome == "queued":
        await message.answer("🔎 Ищем нового собеседника. Поиск можно отменить кнопкой ниже.", reply_markup=app_keyboard(user_id))
    else:
        text = "✅ Новый собеседник найден! Можешь сразу писать сообщение."
        await message.answer(text, reply_markup=app_keyboard(user_id))
        await bot.send_message(partner_id, text, reply_markup=app_keyboard(partner_id))


@router.message(F.text == BTN_END)
async def end_chat_from_menu(message, bot: Bot):
    user_id = message.from_user.id
    user = await db.get_user(user_id)
    if not user or user["status"] != "in_chat" or not user["current_dialog_id"]:
        await message.answer("У тебя нет активного диалога.", reply_markup=app_keyboard(user_id))
        return
    dialog = await db.get_dialog(user["current_dialog_id"])
    partner_id = dialog["user2_id"] if dialog["user1_id"] == user_id else dialog["user1_id"]
    await db.end_dialog(dialog["dialog_id"])
    for participant_id in (user_id, partner_id):
        await db.set_status(participant_id, "registered")
        await db.set_current_dialog(participant_id, None)
    await message.answer("Диалог завершён.", reply_markup=app_keyboard(user_id))
    await bot.send_message(partner_id, "Собеседник завершил диалог.", reply_markup=app_keyboard(partner_id))


@router.callback_query(F.data == "find_partner")
async def find_partner(callback: CallbackQuery, bot: Bot):
    if callback.from_user.id != ADMIN_ID and await db.is_banned(callback.from_user.id):
        await callback.answer("Доступ к чату ограничен модератором.", show_alert=True)
        return
    user = await db.get_user(callback.from_user.id)

    if not user or not user["gender"] or not user["age"]:
        await callback.answer("Сначала пройди регистрацию: /start", show_alert=True)
        return

    if user["status"] == "in_chat":
        await callback.answer("Ты уже в диалоге!", show_alert=True)
        return

    outcome, partner_id, dialog_id = await db.enqueue_or_match(
        callback.from_user.id, user["gender"], user["age"]
    )

    if outcome == "in_chat":
        await callback.answer("Ты уже в диалоге!", show_alert=True)
        return

    if outcome == "queued":
        await callback.message.edit_text(
            "🔎 Ищем собеседника...", reply_markup=search_cancel_kb()
        )
        await callback.answer()
        return

    # Матч и смена обоих статусов уже выполнены одной транзакцией.

    await callback.message.edit_text(
        "✅ Собеседник найден! Пиши что угодно — текст, фото, видео, кружочки 🎉",
        reply_markup=chat_menu_kb(),
    )
    await bot.send_message(
        partner_id,
        "✅ Собеседник найден! Пиши что угодно — текст, фото, видео, кружочки 🎉",
        reply_markup=chat_menu_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "find_new_partner")
async def find_new_partner(callback: CallbackQuery, bot: Bot):
    user_id = callback.from_user.id
    if user_id != ADMIN_ID and await db.is_banned(user_id):
        await callback.answer("Доступ к чату ограничен модератором.", show_alert=True)
        return

    user = await db.get_user(user_id)
    if not user or not user["gender"] or not user["age"]:
        await callback.answer("Сначала пройди регистрацию: /start", show_alert=True)
        return

    if user["status"] == "in_chat" and user["current_dialog_id"]:
        dialog = await db.get_dialog(user["current_dialog_id"])
        if dialog and dialog["is_active"]:
            old_partner_id = dialog["user2_id"] if dialog["user1_id"] == user_id else dialog["user1_id"]
            await db.end_dialog(dialog["dialog_id"])
            for participant_id in (user_id, old_partner_id):
                await db.set_status(participant_id, "registered")
                await db.set_current_dialog(participant_id, None)

            search_kb = InlineKeyboardBuilder()
            search_kb.button(text="🔍 Найти собеседника", callback_data="find_partner")
            await bot.send_message(
                old_partner_id,
                "Собеседник завершил диалог и ищет нового.",
                reply_markup=search_kb.as_markup(),
            )
        else:
            await db.set_status(user_id, "registered")
            await db.set_current_dialog(user_id, None)

    outcome, partner_id, _dialog_id = await db.enqueue_or_match(
        user_id, user["gender"], user["age"]
    )
    if outcome == "in_chat":
        await callback.answer("Сначала заверши текущий диалог.", show_alert=True)
        return

    if outcome == "queued":
        await callback.message.edit_text(
            "🔎 Ищем нового собеседника...", reply_markup=search_cancel_kb()
        )
    else:
        text = "✅ Новый собеседник найден! Пиши что угодно — текст, фото, видео, кружочки 🎉"
        await callback.message.edit_text(text, reply_markup=chat_menu_kb())
        await bot.send_message(partner_id, text, reply_markup=chat_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "cancel_search")
async def cancel_search(callback: CallbackQuery):
    await db.remove_from_queue(callback.from_user.id)
    await db.set_status(callback.from_user.id, "registered")

    kb = InlineKeyboardBuilder()
    kb.button(text="🔍 Найти собеседника", callback_data="find_partner")
    await callback.message.edit_text("Поиск отменён.", reply_markup=kb.as_markup())
    await callback.answer()


@router.callback_query(F.data == "end_chat")
async def end_chat(callback: CallbackQuery, bot: Bot):
    user = await db.get_user(callback.from_user.id)

    if not user or user["status"] != "in_chat" or not user["current_dialog_id"]:
        await callback.answer("У тебя нет активного диалога.", show_alert=True)
        return

    dialog_id = user["current_dialog_id"]
    dialog = await db.get_dialog(dialog_id)
    partner_id = dialog["user2_id"] if dialog["user1_id"] == callback.from_user.id else dialog["user1_id"]

    await db.end_dialog(dialog_id)
    await db.set_status(callback.from_user.id, "registered")
    await db.set_status(partner_id, "registered")
    await db.set_current_dialog(callback.from_user.id, None)
    await db.set_current_dialog(partner_id, None)
    kb = InlineKeyboardBuilder()
    kb.button(text="🔍 Найти собеседника", callback_data="find_partner")

    await callback.message.edit_text("Диалог завершён.", reply_markup=kb.as_markup())
    await bot.send_message(
        partner_id, "Собеседник завершил диалог.", reply_markup=kb.as_markup()
    )
    await callback.answer()

