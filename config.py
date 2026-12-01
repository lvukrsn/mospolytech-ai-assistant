import os

from dotenv import load_dotenv


load_dotenv()


def get_bot_token() -> str:
    """Read the Telegram token from the environment."""
    token = os.getenv("BOT_TOKEN", "").strip()

    if not token or token == "your_telegram_bot_token":
        raise RuntimeError(
            "Не задан BOT_TOKEN. Создайте файл .env на основе .env.example "
            "и укажите токен Telegram-бота."
        )

    return token
