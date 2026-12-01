from aiogram import Router
from aiogram.types import Message

from services.assistant import answer_question


router = Router()


@router.message()
async def handle_text_message(message: Message) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправь вопрос текстом.")
        return

    answer = await answer_question(message.text)
    await message.answer(answer)
