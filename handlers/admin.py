from aiogram import F, Bot, Router
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from html import escape

import database as db
from config import ADMIN_ID
from handlers.reporting import REPORT_REASONS
from handlers.user_links import profile_link

router = Router()


def _name(username: str | None, user_id: int) -> str:
    return f"@{username}" if username else f"ID {user_id}"


def _dialog_keyboard(dialog):
    kb = InlineKeyboardBuilder()
    dialog_id = dialog["dialog_id"]
    kb.button(text=f"📂 Открыть диалог #{dialog_id}", callback_data=f"review_{dialog_id}")
    for uid, username in (
        (dialog["user1_id"], dialog["user1_username"]),
        (dialog["user2_id"], dialog["user2_username"]),
    ):
        kb.button(text=f"🚫 Забанить {_name(username, uid)}", callback_data=f"admin_ban_{uid}")
    if dialog["is_active"]:
        kb.button(text="⏹ Завершить диалог", callback_data=f"admin_end_{dialog_id}")
    kb.adjust(1)
    return kb.as_markup()


def _admin_menu_keyboard():
    kb = InlineKeyboardBuilder()
    kb.button(text="🟢 Активные диалоги", callback_data="admin_menu_active")
    kb.button(text="🗂 Все диалоги", callback_data="admin_menu_all")
    kb.button(text="🚩 Жалобы", callback_data="admin_menu_reports")
    kb.button(text="⛔ Блокировки", callback_data="admin_menu_bans")
    kb.adjust(1)
    return kb.as_markup()


async def _send_admin_menu(chat_id: int, bot: Bot):
    await bot.send_message(
        chat_id,
        "🛡 МЕНЮ МОДЕРАЦИИ\nВыбери раздел:",
        reply_markup=_admin_menu_keyboard(),
    )


@router.message(F.text == "🟥 🛡 Открыть админ-панель")
async def open_admin_panel(message: Message, bot: Bot):
    if message.from_user.id != ADMIN_ID:
        await message.answer("Эта кнопка доступна только администратору.")
        return
    await _send_admin_menu(message.chat.id, bot)


@router.callback_query(F.data == "admin_menu_home")
async def admin_menu_home(callback: CallbackQuery, bot: Bot):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недоступно.", show_alert=True)
        return
    await callback.answer()
    await _send_admin_menu(callback.message.chat.id, bot)


async def _dispatch_menu_action(callback: CallbackQuery, bot: Bot, action: str):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недоступно.", show_alert=True)
        return
    handlers = {
        "active": send_active_dialogs,
        "all": send_all_dialogs,
        "reports": send_pending_reports,
        "bans": send_banned_users,
    }
    await callback.answer()
    await handlers[action](callback.message.chat.id, bot)


@router.callback_query(F.data == "admin_menu_active")
async def admin_menu_active(callback: CallbackQuery, bot: Bot):
    await _dispatch_menu_action(callback, bot, "active")


@router.callback_query(F.data == "admin_menu_all")
async def admin_menu_all(callback: CallbackQuery, bot: Bot):
    await _dispatch_menu_action(callback, bot, "all")


@router.callback_query(F.data == "admin_menu_reports")
async def admin_menu_reports(callback: CallbackQuery, bot: Bot):
    await _dispatch_menu_action(callback, bot, "reports")


@router.callback_query(F.data == "admin_menu_bans")
async def admin_menu_bans(callback: CallbackQuery, bot: Bot):
    await _dispatch_menu_action(callback, bot, "bans")


async def send_active_dialogs(chat_id: int, bot: Bot):
    dialogs = await db.get_active_dialogs()
    if not dialogs:
        await bot.send_message(chat_id, "Сейчас активных диалогов нет.", reply_markup=_admin_menu_keyboard())
        return

    await bot.send_message(chat_id, f"🟥 Активных диалогов в списке: {len(dialogs)} (показаны последние 12).", reply_markup=_admin_menu_keyboard())
    for dialog in dialogs:
        first = profile_link(dialog["user1_id"], dialog["user1_username"])
        second = profile_link(dialog["user2_id"], dialog["user2_username"])
        text = (
            f"Диалог #{dialog['dialog_id']}\n"
            f"{first} · ID {dialog['user1_id']} · {dialog['user1_age'] or '?'} лет\n"
            f"{second} · ID {dialog['user2_id']} · {dialog['user2_age'] or '?'} лет\n"
            f"Сообщений: {dialog['message_count']}\n"
            f"Начат: {dialog['started_at']}"
        )
        await bot.send_message(chat_id, text, reply_markup=_dialog_keyboard(dialog), parse_mode="HTML")


async def send_all_dialogs(chat_id: int, bot: Bot):
    dialogs = await db.get_all_dialogs(limit=50)
    if not dialogs:
        await bot.send_message(chat_id, "Диалогов пока нет.", reply_markup=_admin_menu_keyboard())
        return

    active_count = sum(bool(dialog["is_active"]) for dialog in dialogs)
    await bot.send_message(
        chat_id,
        f"🗂 Последние диалоги: {len(dialogs)} (в списке активных: {active_count}). "
        "Показаны последние 50; можно открыть историю каждого.",
        reply_markup=_admin_menu_keyboard(),
    )
    for dialog in dialogs:
        first = profile_link(dialog["user1_id"], dialog["user1_username"])
        second = profile_link(dialog["user2_id"], dialog["user2_username"])
        status = "🟢 Активен" if dialog["is_active"] else "⚫ Завершён"
        ended = f"\nЗавершён: {dialog['ended_at']}" if dialog["ended_at"] else ""
        text = (
            f"Диалог #{dialog['dialog_id']} · {status}\n"
            f"{first} · ID {dialog['user1_id']} · {dialog['user1_age'] or '?'} лет\n"
            f"{second} · ID {dialog['user2_id']} · {dialog['user2_age'] or '?'} лет\n"
            f"Сообщений: {dialog['message_count']}\n"
            f"Начат: {dialog['started_at']}{ended}"
        )
        await bot.send_message(chat_id, text, reply_markup=_dialog_keyboard(dialog), parse_mode="HTML")


async def send_pending_reports(chat_id: int, bot: Bot):
    reports = await db.get_pending_reports()
    if not reports:
        await bot.send_message(chat_id, "Новых жалоб нет.", reply_markup=_admin_menu_keyboard())
        return

    await bot.send_message(chat_id, f"🛡 Жалобы на рассмотрение: {len(reports)}.", reply_markup=_admin_menu_keyboard())
    for report in reports:
        kb = InlineKeyboardBuilder()
        kb.button(text=f"📂 Открыть диалог #{report['dialog_id']}", callback_data=f"review_{report['dialog_id']}")
        kb.button(text="✅ Отметить рассмотренной", callback_data=f"report_resolve_{report['report_id']}")
        kb.button(
            text=f"🚫 Забанить {_name(report['reported_username'], report['reported_user_id'])}",
            callback_data=f"admin_ban_{report['reported_user_id']}",
        )
        kb.adjust(1)
        reason = REPORT_REASONS.get(report["reason"], report["reason"])
        details = escape((report["details"] or "не указаны")[:700])
        text = (
            f"Жалоба #{report['report_id']} · {report['created_at']}\n"
            f"Причина: {reason}\n"
            f"От: {profile_link(report['reporter_id'], report['reporter_username'])} · ID {report['reporter_id']}\n"
            f"На: {profile_link(report['reported_user_id'], report['reported_username'])} · ID {report['reported_user_id']}\n"
            f"Подробности: {details}"
        )
        await bot.send_message(chat_id, text, reply_markup=kb.as_markup(), parse_mode="HTML")


async def send_banned_users(chat_id: int, bot: Bot):
    users = await db.get_banned_users()
    if not users:
        await bot.send_message(chat_id, "Заблокированных пользователей нет.", reply_markup=_admin_menu_keyboard())
        return

    await bot.send_message(chat_id, f"🚫 Заблокированные пользователи: {len(users)}.", reply_markup=_admin_menu_keyboard())
    for user in users:
        kb = InlineKeyboardBuilder()
        kb.button(text="↩️ Снять блокировку", callback_data=f"admin_unban_{user['user_id']}")
        await bot.send_message(
            chat_id,
            f"{profile_link(user['user_id'], user['username'])} · ID {user['user_id']}\n"
            f"Причина: {escape(user['reason'])}\nДата: {user['banned_at']}",
            reply_markup=kb.as_markup(),
            parse_mode="HTML",
        )


async def handle_admin_action(action: str, message: Message, bot: Bot):
    actions = {
        "admin_active_dialogs": send_active_dialogs,
        "admin_all_dialogs": send_all_dialogs,
        "admin_pending_reports": send_pending_reports,
        "admin_banned_users": send_banned_users,
    }
    handler = actions.get(action)
    if handler:
        await handler(message.chat.id, bot)
    else:
        await message.answer("Неизвестная команда панели модератора.")


@router.callback_query(F.data.startswith("admin_ban_"))
async def ask_to_ban(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недоступно.", show_alert=True)
        return
    try:
        user_id = int(callback.data.removeprefix("admin_ban_"))
    except ValueError:
        await callback.answer("Некорректный ID.", show_alert=True)
        return
    if user_id == ADMIN_ID or not await db.get_user(user_id):
        await callback.answer("Этого пользователя нельзя заблокировать.", show_alert=True)
        return

    user = await db.get_user(user_id)
    kb = InlineKeyboardBuilder()
    kb.button(text="Да, заблокировать", callback_data=f"admin_confirm_ban_{user_id}")
    kb.button(text="Отмена", callback_data="admin_cancel_ban")
    kb.adjust(1)
    await callback.message.answer(
        f"Подтвердить блокировку {_name(user['username'], user_id)}? Пользователь больше не сможет искать пары и писать в чат.",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_confirm_ban_"))
async def confirm_ban(callback: CallbackQuery, bot: Bot):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недоступно.", show_alert=True)
        return
    try:
        user_id = int(callback.data.removeprefix("admin_confirm_ban_"))
    except ValueError:
        await callback.answer("Некорректный ID.", show_alert=True)
        return
    if user_id == ADMIN_ID or not await db.get_user(user_id):
        await callback.answer("Этого пользователя нельзя заблокировать.", show_alert=True)
        return

    user = await db.get_user(user_id)
    dialog_id = user["current_dialog_id"]
    if dialog_id:
        dialog = await db.get_dialog(dialog_id)
        if dialog and dialog["is_active"] and user_id in (dialog["user1_id"], dialog["user2_id"]):
            partner_id = dialog["user2_id"] if dialog["user1_id"] == user_id else dialog["user1_id"]
            await db.end_dialog(dialog_id)
            await db.set_status(partner_id, "registered")
            await db.set_current_dialog(partner_id, None)
            try:
                await bot.send_message(partner_id, "Диалог завершён.")
            except Exception:
                pass
    await db.remove_from_queue(user_id)
    await db.set_status(user_id, "registered")
    await db.set_current_dialog(user_id, None)
    await db.ban_user(user_id, "Заблокирован модератором", ADMIN_ID)
    await callback.message.answer(f"Пользователь {_name(user['username'], user_id)} заблокирован.")
    await callback.answer("Готово.")


@router.callback_query(F.data == "admin_cancel_ban")
async def cancel_ban(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недоступно.", show_alert=True)
        return
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer("Отменено.")


@router.callback_query(F.data.startswith("admin_unban_"))
async def unban(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недоступно.", show_alert=True)
        return
    try:
        user_id = int(callback.data.removeprefix("admin_unban_"))
    except ValueError:
        await callback.answer("Некорректный ID.", show_alert=True)
        return
    if await db.unban_user(user_id):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.answer("Блокировка снята.")
    else:
        await callback.answer("Пользователь не найден в списке блокировок.", show_alert=True)


@router.callback_query(F.data.startswith("admin_end_"))
async def end_dialog(callback: CallbackQuery, bot: Bot):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недоступно.", show_alert=True)
        return
    try:
        dialog_id = int(callback.data.removeprefix("admin_end_"))
    except ValueError:
        await callback.answer("Некорректный номер диалога.", show_alert=True)
        return
    dialog = await db.get_dialog(dialog_id)
    if not dialog or not dialog["is_active"]:
        await callback.answer("Диалог уже завершён.", show_alert=True)
        return
    await db.end_dialog(dialog_id)
    for uid in (dialog["user1_id"], dialog["user2_id"]):
        await db.set_status(uid, "registered")
        await db.set_current_dialog(uid, None)
        try:
            await bot.send_message(uid, "Диалог завершён модератором.")
        except Exception:
            pass
    await callback.message.answer(f"Диалог #{dialog_id} завершён.")
    await callback.answer("Готово.")

