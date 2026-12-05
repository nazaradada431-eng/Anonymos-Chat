import hashlib
import hmac
import io
import json
import logging
import os
import time
from urllib.parse import parse_qsl

from aiohttp import web

import database as db
from config import ADMIN_ID, APP_ALLOWED_USER_IDS, BOT_TOKEN

logger = logging.getLogger(__name__)


@web.middleware
async def cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        response = web.Response(status=204)
    else:
        try:
            response = await handler(request)
        except web.HTTPException as error:
            response = error
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
    response.headers["Access-Control-Max-Age"] = "600"
    return response


def _validate_init_data(raw_data: str) -> int:
    fields = dict(parse_qsl(raw_data, keep_blank_values=True))
    received_hash = fields.pop("hash", None)
    if not received_hash:
        raise web.HTTPUnauthorized(text="Missing Telegram signature")

    check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        raise web.HTTPUnauthorized(text="Invalid Telegram signature")

    try:
        auth_date = int(fields["auth_date"])
        user = json.loads(fields["user"])
        user_id = int(user["id"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        raise web.HTTPUnauthorized(text="Invalid Telegram user data")

    if auth_date > time.time() + 60 or time.time() - auth_date > 86400:
        raise web.HTTPUnauthorized(text="Expired Telegram session")
    if user_id not in APP_ALLOWED_USER_IDS:
        raise web.HTTPForbidden(text="User is not allowed to use the app")
    return user_id


def _authorized_user(request: web.Request, admin_only: bool = False) -> int:
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("tma "):
        raise web.HTTPUnauthorized(text="Telegram authorization required")
    user_id = _validate_init_data(authorization[4:])
    if admin_only and user_id != ADMIN_ID:
        raise web.HTTPForbidden(text="Administrator access required")
    return user_id


def _profile(user, user_id: int) -> dict:
    return {
        "id": user_id,
        "username": user["username"] if user else None,
        "age": user["age"] if user else None,
        "gender": user["gender"] if user else None,
    }


def _dialog_json(dialog) -> dict:
    return {
        "id": dialog["dialog_id"],
        "active": bool(dialog["is_active"]),
        "message_count": dialog["message_count"],
        "started_at": dialog["started_at"],
        "ended_at": dialog["ended_at"],
        "user1": _profile(
            {"username": dialog["user1_username"], "age": dialog["user1_age"], "gender": dialog["user1_gender"]},
            dialog["user1_id"],
        ),
        "user2": _profile(
            {"username": dialog["user2_username"], "age": dialog["user2_age"], "gender": dialog["user2_gender"]},
            dialog["user2_id"],
        ),
    }


async def health(_request: web.Request):
    return web.json_response({"status": "ok"})


async def list_dialogs(request: web.Request):
    _authorized_user(request, admin_only=True)
    scope = request.query.get("scope", "all")
    if scope == "active":
        rows = await db.get_active_dialogs(limit=100)
    elif scope == "all":
        rows = await db.get_all_dialogs(limit=100)
    else:
        raise web.HTTPBadRequest(text="scope must be active or all")
    return web.json_response({"dialogs": [_dialog_json(row) for row in rows]})


async def get_dialog_history(request: web.Request):
    _authorized_user(request, admin_only=True)
    try:
        dialog_id = int(request.match_info["dialog_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid dialog ID")

    dialog = await db.get_dialog(dialog_id)
    if not dialog:
        raise web.HTTPNotFound(text="Dialog not found")

    user1 = await db.get_user(dialog["user1_id"])
    user2 = await db.get_user(dialog["user2_id"])
    messages = await db.get_dialog_messages(dialog_id)
    return web.json_response({
        "dialog": {
            "id": dialog_id,
            "active": bool(dialog["is_active"]),
            "started_at": dialog["started_at"],
            "ended_at": dialog["ended_at"],
            "user1": _profile(user1, dialog["user1_id"]),
            "user2": _profile(user2, dialog["user2_id"]),
        },
        "messages": [
            {
                "id": message["id"],
                "sender_id": message["sender_id"],
                "content_type": message["content_type"],
                "text": message["text_content"],
                "sent_at": message["sent_at"],
                "has_media": bool(message["file_id"]),
            }
            for message in messages
        ],
    })


async def get_dialog_media(request: web.Request):
    _authorized_user(request, admin_only=True)
    try:
        dialog_id = int(request.match_info["dialog_id"])
        message_id = int(request.match_info["message_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid message ID")

    message = await db.get_dialog_message(dialog_id, message_id)
    if not message or not message["file_id"]:
        raise web.HTTPNotFound(text="Media not found")

    try:
        telegram_file = await request.app["bot"].get_file(message["file_id"])
        contents = io.BytesIO()
        await request.app["bot"].download_file(telegram_file.file_path, destination=contents)
    except Exception:
        logger.exception("Could not download moderation media for dialog %s", dialog_id)
        raise web.HTTPBadGateway(text="Could not load media from Telegram")

    mime_types = {
        "photo": "image/jpeg",
        "video": "video/mp4",
        "video_note": "video/mp4",
        "voice": "audio/ogg",
        "animation": "video/mp4",
        "sticker": "image/webp",
    }
    return web.Response(
        body=contents.getvalue(),
        content_type=mime_types.get(message["content_type"], "application/octet-stream"),
        headers={"Cache-Control": "private, no-store"},
    )


async def list_reports(request: web.Request):
    _authorized_user(request, admin_only=True)
    reports = await db.get_pending_reports(limit=100)
    return web.json_response({
        "reports": [dict(row) for row in reports]
    })


async def resolve_report(request: web.Request):
    _authorized_user(request, admin_only=True)
    try:
        report_id = int(request.match_info["report_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid report ID")
    if not await db.resolve_report(report_id):
        raise web.HTTPNotFound(text="Report not found")
    return web.json_response({"ok": True})


async def list_bans(request: web.Request):
    _authorized_user(request, admin_only=True)
    users = await db.get_banned_users(limit=100)
    return web.json_response({"users": [dict(row) for row in users]})


async def _end_active_dialog(dialog_id: int, bot):
    dialog = await db.get_dialog(dialog_id)
    if not dialog or not dialog["is_active"]:
        return None
    await db.end_dialog(dialog_id)
    participants = (dialog["user1_id"], dialog["user2_id"])
    for user_id in participants:
        await db.set_status(user_id, "registered")
        await db.set_current_dialog(user_id, None)
    for user_id in participants:
        try:
            await bot.send_message(user_id, "Диалог завершён модератором.")
        except Exception:
            logger.exception("Could not notify user %s that dialog %s ended", user_id, dialog_id)
    return dialog


async def end_dialog(request: web.Request):
    _authorized_user(request, admin_only=True)
    try:
        dialog_id = int(request.match_info["dialog_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid dialog ID")
    dialog = await _end_active_dialog(dialog_id, request.app["bot"])
    if not dialog:
        raise web.HTTPNotFound(text="Active dialog not found")
    return web.json_response({"ok": True})


async def ban_user(request: web.Request):
    admin_id = _authorized_user(request, admin_only=True)
    try:
        user_id = int(request.match_info["user_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid user ID")
    if user_id == ADMIN_ID:
        raise web.HTTPForbidden(text="Cannot ban the administrator")
    user = await db.get_user(user_id)
    if not user:
        raise web.HTTPNotFound(text="User not found")

    dialog_id = user["current_dialog_id"]
    if dialog_id:
        dialog = await db.get_dialog(dialog_id)
        if dialog and dialog["is_active"]:
            await _end_active_dialog(dialog_id, request.app["bot"])

    await db.remove_from_queue(user_id)
    await db.set_status(user_id, "registered")
    await db.set_current_dialog(user_id, None)
    await db.ban_user(user_id, "Заблокирован администратором", admin_id)
    try:
        await request.app["bot"].send_message(user_id, "Доступ к чату ограничен модератором.")
    except Exception:
        logger.exception("Could not notify banned user %s", user_id)
    return web.json_response({"ok": True})


async def unban_user(request: web.Request):
    _authorized_user(request, admin_only=True)
    try:
        user_id = int(request.match_info["user_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid user ID")
    if not await db.unban_user(user_id):
        raise web.HTTPNotFound(text="User is not banned")
    return web.json_response({"ok": True})


def create_api_app(bot):
    app = web.Application(middlewares=[cors_middleware], client_max_size=1024 * 1024)
    app["bot"] = bot
    app.router.add_get("/health", health)
    app.router.add_get("/api/admin/dialogs", list_dialogs)
    app.router.add_get("/api/admin/dialogs/{dialog_id}", get_dialog_history)
    app.router.add_get(
        "/api/admin/dialogs/{dialog_id}/messages/{message_id}/media", get_dialog_media
    )
    app.router.add_get("/api/admin/reports", list_reports)
    app.router.add_post("/api/admin/reports/{report_id}/resolve", resolve_report)
    app.router.add_get("/api/admin/bans", list_bans)
    app.router.add_post("/api/admin/dialogs/{dialog_id}/end", end_dialog)
    app.router.add_post("/api/admin/users/{user_id}/ban", ban_user)
    app.router.add_post("/api/admin/users/{user_id}/unban", unban_user)
    return app


async def start_api_server(bot):
    app = create_api_app(bot)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()
    logger.info("Admin API listening on port %s", port)
    return runner

