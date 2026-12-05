# Anonymos Chat

Telegram anonymous chat bot with a Telegram Web App.

## Setup

1. Install Python 3.11 or newer.
2. Create and activate a virtual environment.
3. Install dependencies with `pip install -r requirements.txt`.
4. Set the `BOT_TOKEN` environment variable using a token from BotFather.
5. Start the bot with `python bot.py`.

On PowerShell, set the token for the current terminal with:

```powershell
$env:BOT_TOKEN = "YOUR_BOT_TOKEN"
python bot.py
```

The Web App source is in `webapp/index.html`. Set `WEBAPP_URL` to its HTTPS GitHub Pages URL when configuring the bot.

Do not commit bot tokens, local environment files, the SQLite database, or virtual environments.
