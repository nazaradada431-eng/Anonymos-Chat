from aiogram import Router, F, Bot
from aiogram.types import Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import database as db
from config import ADMIN_ID, MODERATION_MESSAGE_THRESHOLD

router = Router()


def _content_type_and_file_id(message: Message):
    if message.text:
        return "text", message.text, None
    if message.photo:
        return "photo", message.caption, message.photo[-1].file_id
    if message.video:
        return "video", message.caption, message.video.file_id
    if message.video_note:
        return "video_note", None, message.video_note.file_id
    if message.voice:
        return "voice", None, message.voice.file_id
    if message.sticker:
        return "sticker", None, message.sticker.file_id
    if message.document:
        return "document", message.caption, message.document.file_id
    if message.animation:
        return "animation", message.caption, message.animation.file_id
    return "unknown", None, None


@router.message(F.text | F.photo | F.video | F.video_note | F.voice | F.sticker | F.document | F.animation)
async def relay_message(message: Message, bot: Bot):
    if await db.is_banned(message.from_user.id):
        await message.answer("Доступ к чату ограничен модератором.")
        return
    user = await db.get_user(message.from_user.id)

    if not user or user["status"] != "in_chat" or not user["current_dialog_id"]:
        # сообщение не в активном диалоге — игнорируем (главное меню обрабатывается через callback-кнопки)
        return

    dialog_id = user["current_dialog_id"]
    dialog = await db.get_dialog(dialog_id)
    if not dialog or not dialog["is_active"]:
        return

    partner_id = (
        dialog["user2_id"] if dialog["user1_id"] == message.from_user.id else dialog["user1_id"]
    )

    # Пересылаем копией — без упоминания имени/юзернейма отправителя (анонимность)
    await bot.copy_message(
        chat_id=partner_id,
        from_chat_id=message.chat.id,
        message_id=message.message_id,
    )

    content_type, text_content, file_id = _content_type_and_file_id(message)
    row = await db.log_message(dialog_id, message.from_user.id, content_type, text_content, file_id)

    message_count, already_flagged = row[0], row[1]

    if message_count >= MODERATION_MESSAGE_THRESHOLD and not already_flagged:
        await db.mark_flagged(dialog_id)
        await notify_admin_dialog_flagged(bot, dialog_id)


async def notify_admin_dialog_flagged(bot: Bot, dialog_id: int):
    dialog = await db.get_dialog(dialog_id)
    user1 = await db.get_user(dialog["user1_id"])
    user2 = await db.get_user(dialog["user2_id"])

    def _fmt(u, uid):
        name = f"@{u['username']}" if u and u["username"] else str(uid)
        gender = {"male": "муж", "female": "жен"}.get(u["gender"] if u else None, "?")
        age = u["age"] if u and u["age"] else "?"
        return f"{name} ({gender}, {age})"

    kb = InlineKeyboardBuilder()
    kb.button(text="📂 Открыть переписку", callback_data=f"review_{dialog_id}")

    await bot.send_message(
        ADMIN_ID,
        f"⚠️ Диалог #{dialog_id} достиг порога модерации "
        f"({MODERATION_MESSAGE_THRESHOLD}+ сообщений).\n"
        f"{_fmt(user1, dialog['user1_id'])} ↔ {_fmt(user2, dialog['user2_id'])}",
        reply_markup=kb.as_markup(),
    )

