from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message


router = Router()


@router.message(Command("start"))
async def start_command(message: Message) -> None:
    await message.answer(
        "Привет! Я MosPolytech AI Assistant 👋\n\n"
        "Я создаюсь как помощник для первокурсников Московского Политеха. "
        "В будущем смогу помогать с расписанием, аудиториями и "
        "университетскими процедурами.\n\n"
        "Используй /help, чтобы посмотреть доступные команды."
    )


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(
        "Пока доступны команды:\n"
        "/start — начать работу\n"
        "/help — показать эту справку\n\n"
        "База знаний и подключение ИИ находятся в разработке."
    )
