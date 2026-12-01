import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx


MOSRASP_API_URL = "https://mosrasp.ru/api/groups/{group}/timeline"
# MosRasp uses the same value as its client-side "buster" in the v parameter.
# Update this value if the website publishes a new client version.
MOSRASP_BUSTER = "d98d2a35c4bc"
MOSCOW_TZ = ZoneInfo("Europe/Moscow")
MAX_RANGE_DAYS = 7
logger = logging.getLogger(__name__)

WEEKDAYS = (
    "понедельник",
    "вторник",
    "среда",
    "четверг",
    "пятница",
    "суббота",
    "воскресенье",
)


class ScheduleError(Exception):
    """Raised when MosRasp schedule data cannot be retrieved or understood."""


async def fetch_schedule(group: str, date_from: date, date_to: date) -> dict:
    """Fetch a group's schedule from the MosRasp timeline endpoint."""
    if date_to < date_from:
        raise ScheduleError("Дата окончания периода не может быть раньше даты начала.")

    if (date_to - date_from).days + 1 > MAX_RANGE_DAYS:
        raise ScheduleError(f"За один запрос можно получить не более {MAX_RANGE_DAYS} дней.")

    url = MOSRASP_API_URL.format(group=group)
    params = {
        "from": date_from.isoformat(),
        "to": date_to.isoformat(),
        "v": MOSRASP_BUSTER,
    }

    try:
        async with httpx.AsyncClient(
            timeout=20.0,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; MosPolytech-AI-Assistant/1.0)",
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://mosrasp.ru/",
            },
        ) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        logger.warning(
            "MosRasp returned HTTP %s for group %s (%s to %s)",
            status, group, date_from, date_to,
        )
        if status == 404:
            raise ScheduleError(f"Группа {group} не найдена в MosRasp.") from error
        raise ScheduleError(
            f"MosRasp вернул ошибку HTTP {status}. Попробуй позже."
        ) from error
    except httpx.TimeoutException as error:
        logger.warning("MosRasp request timed out for group %s", group)
        raise ScheduleError(
            "MosRasp не ответил вовремя. Попробуй повторить запрос."
        ) from error
    except (httpx.HTTPError, ValueError) as error:
        logger.exception("Could not retrieve schedule from MosRasp for group %s", group)
        raise ScheduleError(
            "Не удалось связаться с MosRasp или разобрать его ответ. "
            "Подробности есть в консоли, где запущен бот."
        ) from error

    if not isinstance(data, dict) or not isinstance(data.get("days"), list):
        logger.error("Unexpected MosRasp response for group %s: %r", group, data)
        raise ScheduleError("MosRasp вернул ответ в неожиданном формате.")

    return data


def format_schedule(data: dict, group: str) -> str:
    """Convert MosRasp timeline JSON into a readable Telegram message."""
    lines = [f"📅 Расписание группы {group}"]

    for day in data["days"]:
        day_date = date.fromisoformat(day["date"])
        day_title = f"{day_date:%d.%m.%Y} ({WEEKDAYS[day_date.weekday()]})"
        lessons = [
            item for item in day.get("items", [])
            if item.get("type") == "lesson"
        ]

        lines.append(f"\n<b>{day_title}</b>")

        if not lessons:
            lines.append("Занятий нет.")
            continue

        for lesson in sorted(lessons, key=lambda item: item.get("start", "")):
            start = _format_time(lesson.get("start"))
            end = _format_time(lesson.get("end"))
            subject = _escape(lesson.get("subject") or "Название не указано")
            kind = _escape(lesson.get("kind") or "")

            lines.append(f"\n<b>{start}–{end}</b> · {subject}")
            if kind:
                lines.append(kind)

            if lesson.get("is_online"):
                lines.append("🌐 Онлайн")
            else:
                campus = (lesson.get("campus") or {}).get("title")
                rooms = [
                    room.get("name")
                    for room in lesson.get("rooms", [])
                    if room.get("name")
                ]
                place = ", ".join(filter(None, [campus, ", ".join(rooms)]))
                if place:
                    lines.append(f"📍 {_escape(place)}")

            teachers = [
                teacher.get("name")
                for teacher in lesson.get("teachers", [])
                if teacher.get("name")
            ]
            if teachers:
                lines.append("👤 " + _escape(", ".join(teachers)))

            for link in lesson.get("links", []):
                if link.get("url") and link.get("text"):
                    lines.append(f"{_escape(link['text'])}: {link['url']}")

    lines.append("\nИсточник: mosrasp.ru")
    return "\n".join(lines)


def _format_time(value: str | None) -> str:
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).strftime("%H:%M")
    except ValueError:
        return "—"


def _escape(value: str) -> str:
    """Escape text for Telegram HTML parse mode."""
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def default_date_range() -> tuple[date, date]:
    today = datetime.now(MOSCOW_TZ).date()
    return today, today + timedelta(days=6)
