from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery
from aiogram.filters import Command
from handlers.user_links import profile_link

import database as db
from config import ADMIN_ID

router = Router()

CONTENT_TYPE_LABELS = {
    "text": "💬",
    "photo": "🖼",
    "video": "🎥",
    "video_note": "⭕️",
    "voice": "🎤",
    "sticker": "🏷",
    "document": "📄",
    "animation": "🎞",
}


def _only_admin(callback: CallbackQuery) -> bool:
    return callback.from_user.id == ADMIN_ID


@router.callback_query(F.data.startswith("review_"))
async def review_dialog(callback: CallbackQuery, bot: Bot):
    if not _only_admin(callback):
        await callback.answer("Недоступно.", show_alert=True)
        return

    dialog_id = int(callback.data.split("_", 1)[1])
    dialog = await db.get_dialog(dialog_id)
    if not dialog:
        await callback.answer("Диалог не найден.", show_alert=True)
        return

    user1 = await db.get_user(dialog["user1_id"])
    user2 = await db.get_user(dialog["user2_id"])

    def _fmt(u, uid):
        name = f"@{u['username']}" if u and u["username"] else str(uid)
        gender = {"male": "муж", "female": "жен"}.get(u["gender"] if u else None, "?")
        age = u["age"] if u and u["age"] else "?"
        return f"{name} ({gender}, {age} лет)"

    u1_label = f"{_fmt(user1, dialog['user1_id'])} · {profile_link(dialog['user1_id'], user1['username'] if user1 else None)}"
    u2_label = f"{_fmt(user2, dialog['user2_id'])} · {profile_link(dialog['user2_id'], user2['username'] if user2 else None)}"
    u1_name = f"@{user1['username']}" if user1 and user1["username"] else str(dialog["user1_id"])
    u2_name = f"@{user2['username']}" if user2 and user2["username"] else str(dialog["user2_id"])

    header = (
        f"📂 Диалог #{dialog_id}\n"
        f"Участник 1: {u1_label}\n"
        f"Участник 2: {u2_label}\n"
        f"Сообщений: {dialog['message_count']}\n"
        f"{'🟢 Активен' if dialog['is_active'] else '🔴 Завершён'}\n"
        f"———"
    )
    await callback.message.answer(header, parse_mode="HTML")

    messages = await db.get_dialog_messages(dialog_id)
    for msg in messages:
        sender_label = u1_name if msg["sender_id"] == dialog["user1_id"] else u2_name
        emoji = CONTENT_TYPE_LABELS.get(msg["content_type"], "📎")
        prefix = f"{emoji} {sender_label}:"

        if msg["content_type"] == "text":
            await callback.message.answer(f"{prefix} {msg['text_content']}")
        elif msg["content_type"] == "photo":
            await callback.message.answer_photo(
                msg["file_id"], caption=f"{prefix} {msg['text_content'] or ''}"
            )
        elif msg["content_type"] == "video":
            await callback.message.answer_video(
                msg["file_id"], caption=f"{prefix} {msg['text_content'] or ''}"
            )
        elif msg["content_type"] == "video_note":
            await callback.message.answer(prefix)
            await callback.message.answer_video_note(msg["file_id"])
        elif msg["content_type"] == "voice":
            await callback.message.answer_voice(msg["file_id"], caption=prefix)
        elif msg["content_type"] == "sticker":
            await callback.message.answer(prefix)
            await callback.message.answer_sticker(msg["file_id"])
        else:
            await callback.message.answer(f"{prefix} [{msg['content_type']}]")

    await callback.answer()


@router.message(Command("stats"))
async def admin_stats(message, bot: Bot):
    if message.from_user.id != ADMIN_ID:
        return
    # можно расширить: количество пользователей, активных диалогов и т.д.
    await message.answer("Статистика пока не реализована — скажи, что хочешь видеть.")

