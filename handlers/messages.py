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
TEACHER_WORDS = ("преподавател", "учител", "профессор", "доцент")
WEEKDAYS = {
    "понедельник": 0,
    "вторник": 1,
    "среду": 2,
    "среда": 2,
    "среде": 2,
    "четверг": 3,
    "четверга": 3,
    "пятницу": 4,
    "пятница": 4,
    "пятнице": 4,
    "субботу": 5,
    "суббота": 5,
    "субботе": 5,
    "воскресенье": 6,
}
MOSCOW_TZ = ZoneInfo("Europe/Moscow")

# Short-lived conversational context, keyed by Telegram chat.
CHAT_CONTEXT: dict[int, dict[str, str]] = {}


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
        if len(parsed) == 2 and parsed[1] < parsed[0]:
            raise ScheduleError("Дата окончания периода не может быть раньше даты начала.")
        return parsed[0], parsed[1] if len(parsed) > 1 else parsed[0]

    lowered = text.lower()
    today = datetime.now(MOSCOW_TZ).date()

    if "послезавтра" in lowered:
        target = today + timedelta(days=2)
        return target, target
    if "завтра" in lowered:
        target = today + timedelta(days=1)
        return target, target
    if "сегодня" in lowered:
        return today, today

    for weekday, number in WEEKDAYS.items():
        if re.search(rf"\b{weekday}\b", lowered):
            days_ahead = (number - today.weekday()) % 7
            if days_ahead == 0:
                days_ahead = 7
            target = today + timedelta(days=days_ahead)
            return target, target

    if "следующ" in lowered and "недел" in lowered:
        next_monday = today + timedelta(days=(7 - today.weekday()))
        return next_monday, next_monday + timedelta(days=6)

    return default_date_range()


def _extract_teacher_query(text: str) -> str | None:
    lowered = text.lower()
    if not any(word in lowered for word in TEACHER_WORDS) and not re.search(r"\bу\s+[А-ЯЁа-яё-]+", text):
        return None

    # Handles natural requests such as "какие пары у Джунковского".
    match = re.search(r"\bу\s+([А-ЯЁа-яё-]+(?:\s+[А-ЯЁа-яё-]+){0,2})", text, re.IGNORECASE)
    if match:
        name = match.group(1).strip()
        name = re.split(r"\s+(?:сегодня|завтра|в|на|по)\b", name, maxsplit=1, flags=re.IGNORECASE)[0]
        return name.strip(" ?!.,")

    match = re.search(
        r"(?:преподавател[яею]|учител[яею])\s+([А-ЯЁа-яё-]+(?:\s+[А-ЯЁа-яё-]+){0,2})",
        text,
        re.IGNORECASE,
    )
    return match.group(1).strip(" ?!. ,") if match else None


def _is_date_follow_up(text: str) -> bool:
    lowered = text.lower()
    return (
        any(word in lowered for word in ("сегодня", "завтра", "послезавтра", "следующ"))
        or any(re.search(rf"\b{weekday}\b", lowered) for weekday in WEEKDAYS)
        or bool(ISO_DATE_PATTERN.search(text))
        or bool(RU_DATE_PATTERN.search(text))
    )


async def _reply_with_schedule(
    message: Message,
    group: str,
    request_text: str,
    teacher_query: str | None = None,
) -> None:
    try:
        date_from, date_to = _extract_dates(request_text)
        data = await fetch_schedule(group, date_from, date_to)
        answer = format_schedule(
            data,
            group,
            date_from,
            date_to,
            teacher_query=teacher_query,
        )
        await message.answer(answer, parse_mode="HTML")
    except ScheduleError as error:
        await message.answer(str(error))


@router.message()
async def handle_text_message(message: Message) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправь вопрос текстом.")
        return

    text = message.text.strip()
    lowered = text.lower()
    chat_id = message.chat.id
    context = CHAT_CONTEXT.setdefault(chat_id, {})
    group_match = GROUP_PATTERN.search(text)
    teacher_query = _extract_teacher_query(text)
    is_schedule_request = any(word in lowered for word in SCHEDULE_WORDS)
    has_date = _is_date_follow_up(text)

    if lowered.startswith("/schedule"):
        parts = text.split()
        if len(parts) < 2 or not GROUP_PATTERN.fullmatch(parts[1]):
            await message.answer(
                "Укажи группу, например 261-324. "
                "Можно добавить даты: /schedule 261-324 2026-12-14 2026-12-20"
            )
            return
        group = parts[1]
        context["group"] = group
        context.pop("teacher", None)
        await _reply_with_schedule(message, group, text)
        return

    # A group number is a schedule request when it appears on its own or
    # as a follow-up ("а у группы 261-323?").
    if group_match:
        group = group_match.group(1)
        context["group"] = group
        pending_teacher = context.pop("teacher", None)
        if is_schedule_request or pending_teacher or "group" in context:
            await _reply_with_schedule(message, group, text, pending_teacher or teacher_query)
            return

    if teacher_query:
        context["teacher"] = teacher_query
        group = context.get("group")
        if group:
            await _reply_with_schedule(message, group, text, teacher_query)
        else:
            await message.answer(
                f"Могу найти занятия преподавателя «{teacher_query}» в расписании группы. "
                "Напиши номер группы, например 261-324."
            )
        return

    group = context.get("group")
    if group and (is_schedule_request or has_date):
        await _reply_with_schedule(message, group, text, context.get("teacher"))
        return

    if is_schedule_request:
        await message.answer(
            "Конечно! Напиши номер группы, например 261-324, "
            "и я покажу её расписание."
        )
        return

    answer = await answer_question(text)
    await message.answer(answer)
