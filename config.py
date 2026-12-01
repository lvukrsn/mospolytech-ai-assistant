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


def get_groq_api_key() -> str:
    """Read the Groq API key from the environment."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()

    if not api_key or api_key == "your_groq_api_key":
        raise RuntimeError(
            "Не задан GROQ_API_KEY. Добавьте API-ключ Groq в локальный файл .env."
        )

    return api_key


def get_groq_model() -> str:
    """Return the model configured for the Groq API."""
    return os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
