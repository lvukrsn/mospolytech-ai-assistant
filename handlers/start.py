from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message


router = Router()


@router.message(Command("start"))
async def start_command(message: Message) -> None:
    await message.answer(
        "Привет! Я MosPolytech AI Assistant 👋\n\n"
        "Я помогаю студентам Московского Политеха с учебными вопросами "
        "и могу получать расписание групп из MosRasp.\n\n"
        "Используй /help, чтобы посмотреть доступные команды."
    )


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(
        "Доступные команды:\n"
        "/start — начать работу\n"
        "/help — показать справку\n"
        "/schedule 261-324 — расписание группы на ближайшие 7 дней\n"
        "/schedule 261-324 2026-12-14 2026-12-20 — расписание за период\n\n"
        "Также можно написать обычным сообщением: "
        "«Какое расписание у группы 261-324 на следующей неделе?»"
    )
