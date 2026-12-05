import logging
from html import escape

from aiogram import F, Bot, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import database as db
from config import ADMIN_ID
from handlers.menu_button import BTN_REPORT, app_keyboard
from handlers.user_links import profile_link

router = Router()

REPORT_REASONS = {
    "harassment": "Оскорбления или травля",
    "spam": "Спам или реклама",
    "inappropriate": "Неприемлемые материалы",
    "personal_data": "Просьба о личных данных или обман",
    "underage": "Проблема с возрастом",
    "other": "Другая причина",
}


class ReportFlow(StatesGroup):
    awaiting_details = State()


async def _active_dialog(user_id: int):
    user = await db.get_user(user_id)
    if not user or user["status"] != "in_chat" or not user["current_dialog_id"]:
        return None

    dialog = await db.get_dialog(user["current_dialog_id"])
    if not dialog or not dialog["is_active"]:
        return None

    if dialog["user1_id"] == user_id:
        return dialog, dialog["user2_id"]
    if dialog["user2_id"] == user_id:
        return dialog, dialog["user1_id"]
    return None


def _reasons_keyboard():
    kb = InlineKeyboardBuilder()
    for reason, label in REPORT_REASONS.items():
        kb.button(text=label, callback_data=f"report_reason_{reason}")
    kb.button(text="Отмена", callback_data="report_cancel")
    kb.adjust(1)
    return kb.as_markup()


def _details_keyboard():
    kb = InlineKeyboardBuilder()
    kb.button(text="Отправить без подробностей", callback_data="report_skip")
    kb.button(text="Отмена", callback_data="report_cancel")
    kb.adjust(1)
    return kb.as_markup()


async def record_report(reporter_id: int, reason: str, details: str, bot: Bot) -> bool:
    """Save a report about the current partner, notify moderation, and end the chat."""
    if reason not in REPORT_REASONS:
        return False

    current = await _active_dialog(reporter_id)
    if not current:
        return False

    dialog, reported_user_id = current
    report_id, created = await db.create_report(
        dialog["dialog_id"], reporter_id, reported_user_id, reason,
        details.strip()[:700] or None,
    )
    if not created:
        return False

    reporter = await db.get_user(reporter_id)
    reported = await db.get_user(reported_user_id)

    def user_label(user, uid):
        return f"{profile_link(uid, user['username'] if user else None)} (ID {uid})"

    details_text = escape(details.strip()[:700] or "не указаны")
    kb = InlineKeyboardBuilder()
    kb.button(text="Открыть переписку", callback_data=f"review_{dialog['dialog_id']}")
    kb.button(text="Отметить рассмотренной", callback_data=f"report_resolve_{report_id}")
    kb.adjust(1)

    try:
        await bot.send_message(
            ADMIN_ID,
            f"🛡 Жалоба #{report_id}\n"
            f"Причина: {REPORT_REASONS[reason]}\n"
            f"От: {user_label(reporter, reporter_id)}\n"
            f"На: {user_label(reported, reported_user_id)}\n"
            f"Диалог: #{dialog['dialog_id']}\n"
            f"Подробности: {details_text}",
            reply_markup=kb.as_markup(),
            disable_web_page_preview=True,
            parse_mode="HTML",
        )
    except Exception:
        logging.exception("Could not notify admin about report %s", report_id)

    # Завершаем диалог для обоих участников, но не раскрываем собеседнику, что была жалоба.
    await db.end_dialog(dialog["dialog_id"])
    for uid in (reporter_id, reported_user_id):
        await db.set_status(uid, "registered")
        await db.set_current_dialog(uid, None)
    try:
        await bot.send_message(
            reported_user_id,
            "Диалог завершён.",
            reply_markup=app_keyboard(reported_user_id),
        )
    except Exception:
        logging.exception("Could not notify reported user that the dialog ended")

    return True


@router.callback_query(F.data == "report_user")
async def begin_report(callback: CallbackQuery):
    if not await _active_dialog(callback.from_user.id):
        await callback.answer("Сейчас нет активного диалога для жалобы.", show_alert=True)
        return

    await callback.message.answer(
        "Модератор увидит переписку и Telegram ID участников. Выбери причину жалобы. "
        "После отправки текущий диалог завершится.",
        reply_markup=_reasons_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("report_reason_"))
async def choose_report_reason(callback: CallbackQuery, state: FSMContext):
    reason = callback.data.removeprefix("report_reason_")
    current = await _active_dialog(callback.from_user.id)
    if reason not in REPORT_REASONS or not current:
        await callback.answer("Диалог уже завершён. Жалобу отправить не удалось.", show_alert=True)
        return

    await state.update_data(reason=reason)
    await state.set_state(ReportFlow.awaiting_details)
    await callback.message.answer(
        "Если хочешь, напиши коротко, что произошло, не указывая личные данные. "
        "Или отправь жалобу без подробностей.",
        reply_markup=_details_keyboard(),
    )
    await callback.answer()


async def _finish_report(reporter_id: int, state: FSMContext, bot: Bot, response: Message):
    data = await state.get_data()
    await state.clear()
    created = await record_report(reporter_id, data.get("reason", ""), data.get("details", ""), bot)
    if created:
        await response.answer("Жалоба отправлена модератору. Диалог завершён.")
    else:
        await response.answer("Не получилось отправить жалобу: диалог уже завершён или жалоба уже отправлена.")


@router.message(F.text == BTN_REPORT)
async def begin_report_from_menu(message: Message):
    if not await _active_dialog(message.from_user.id):
        await message.answer(
            "Сейчас нет активного диалога для жалобы.",
            reply_markup=app_keyboard(message.from_user.id),
        )
        return
    await message.answer(
        "Модератор увидит переписку и Telegram ID участников. Выбери причину жалобы. "
        "После отправки текущий диалог завершится.",
        reply_markup=_reasons_keyboard(),
    )


@router.message(ReportFlow.awaiting_details, F.text)
async def receive_report_details(message: Message, state: FSMContext, bot: Bot):
    details = message.text.strip()
    if not details:
        await message.answer("Напиши несколько слов или нажми «Отправить без подробностей».")
        return
    data = await state.get_data()
    await state.update_data(details=details[:700])
    await _finish_report(message.from_user.id, state, bot, message)


@router.message(ReportFlow.awaiting_details)
async def reject_report_attachment(message: Message):
    await message.answer("Подробности можно отправить текстом или пропустить кнопкой ниже.")


@router.callback_query(ReportFlow.awaiting_details, F.data == "report_skip")
async def skip_report_details(callback: CallbackQuery, state: FSMContext, bot: Bot):
    await _finish_report(callback.from_user.id, state, bot, callback.message)
    await callback.answer()


@router.callback_query(F.data == "report_cancel")
async def cancel_report(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("Жалоба отменена. Диалог пока продолжается.")
    await callback.answer()


@router.callback_query(F.data.startswith("report_resolve_"))
async def resolve_report(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недоступно.", show_alert=True)
        return

    try:
        report_id = int(callback.data.removeprefix("report_resolve_"))
    except ValueError:
        await callback.answer("Некорректный номер жалобы.", show_alert=True)
        return

    if await db.resolve_report(report_id):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.answer("Жалоба отмечена рассмотренной.")
    else:
        await callback.answer("Жалоба уже отмечена или не найдена.", show_alert=True)

