import asyncio
import logging

from aiogram import Bot, Dispatcher

from config import get_bot_token
from handlers import messages, start


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    bot = Bot(token=get_bot_token())
    dispatcher = Dispatcher()

    dispatcher.include_router(start.router)
    dispatcher.include_router(messages.router)

    try:
        logging.info("MosPolytech AI Assistant is starting...")
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
