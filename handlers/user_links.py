from html import escape


def profile_link(user_id: int, username: str | None = None) -> str:
    """HTML link to a Telegram profile, falling back to a numeric user ID."""
    if username:
        safe_username = escape(username, quote=True)
        return f'<a href="https://t.me/{safe_username}">@{safe_username}</a>'

    return f'<a href="tg://user?id={user_id}">ID {user_id}</a>'

