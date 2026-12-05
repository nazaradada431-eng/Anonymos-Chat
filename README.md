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


## Render Web Service

Run the service with `python bot.py`. It polls Telegram and serves the signed Mini App API on Render's `PORT`; configure `/health` as the health-check route. On Render, `RENDER_EXTERNAL_URL` is used as the API URL automatically. Set `APP_API_URL` only if you need to override it.

The administrator from `config.py` is always allowed to open the Web App. Add any extra Telegram IDs to `APP_ALLOWED_USER_IDS` as comma-separated numbers in the Render environment. Other users use bot buttons and do not receive the `Open` app keyboard.
