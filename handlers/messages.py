import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Router
from aiogram.types import Message

from services.assistant import answer_question
from services.schedule import (
    ScheduleError,
    default_date_range,
    fetch_schedule,
    format_schedule,
)


router = Router()
GROUP_PATTERN = re.compile(r"\b(\d{3}-\d{3})\b")
ISO_DATE_PATTERN = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
RU_DATE_PATTERN = re.compile(r"\b(\d{2}\.\d{2}\.20\d{2})\b")
SCHEDULE_WORDS = ("расписан", "пары", "занятия", "занятий", "уроки")
MOSCOW_TZ = ZoneInfo("Europe/Moscow")

# Chats where the bot has just asked the user to provide a group number.
WAITING_FOR_GROUP: set[int] = set()


def _extract_dates(text: str) -> tuple[date, date]:
    values = ISO_DATE_PATTERN.findall(text)
    if not values:
        values = RU_DATE_PATTERN.findall(text)

    if values:
        try:
            parsed = [
                date.fromisoformat(value) if "-" in value
                else datetime.strptime(value, "%d.%m.%Y").date()
                for value in values[:2]
            ]
        except ValueError as error:
            raise ScheduleError("Не получилось распознать дату. Используй формат ДД.ММ.ГГГГ.") from error
        return parsed[0], parsed[1] if len(parsed) > 1 else parsed[0]

    lowered = text.lower()
    if "завтра" in lowered:
        start = datetime.now(MOSCOW_TZ).date() + timedelta(days=1)
        return start, start
    if "сегодня" in lowered:
        start = datetime.now(MOSCOW_TZ).date()
        return start, start

    if "следующ" in lowered and "недел" in lowered:
        today = datetime.now(MOSCOW_TZ).date()
        next_monday = today + timedelta(days=(7 - today.weekday()))
        return next_monday, next_monday + timedelta(days=6)

    return default_date_range()


async def _reply_with_schedule(message: Message, group: str, text: str) -> None:
    try:
        date_from, date_to = _extract_dates(text)
        data = await fetch_schedule(group, date_from, date_to)
        await message.answer(format_schedule(data, group), parse_mode="HTML")
    except ScheduleError as error:
        await message.answer(str(error))


@router.message()
async def handle_text_message(message: Message) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправь вопрос текстом.")
        return

    text = message.text.strip()
    lowered = text.lower()
    group_match = GROUP_PATTERN.search(text)
    is_schedule_request = any(word in lowered for word in SCHEDULE_WORDS)
    chat_id = message.chat.id

    if lowered.startswith("/schedule"):
        WAITING_FOR_GROUP.discard(chat_id)
        parts = text.split()
        if len(parts) < 2 or not GROUP_PATTERN.fullmatch(parts[1]):
            WAITING_FOR_GROUP.add(chat_id)
            await message.answer(
                "Укажи группу, например 261-324. "
                "Можно добавить даты: /schedule 261-324 2026-12-14 2026-12-20"
            )
            return
        await _reply_with_schedule(message, parts[1], text)
        return

    # If the user replies with only a group number after being asked for it,
    # treat that message as the answer to the pending schedule question.
    if chat_id in WAITING_FOR_GROUP and re.fullmatch(r"\d{3}-\d{3}", text):
        WAITING_FOR_GROUP.discard(chat_id)
        await _reply_with_schedule(message, text, text)
        return

    if is_schedule_request:
        if group_match:
            WAITING_FOR_GROUP.discard(chat_id)
            await _reply_with_schedule(message, group_match.group(1), text)
        else:
            WAITING_FOR_GROUP.add(chat_id)
            await message.answer(
                "Конечно! Напиши номер группы, например 261-324, "
                "и я покажу её расписание."
            )
        return

    answer = await answer_question(text)
    await message.answer(answer)
