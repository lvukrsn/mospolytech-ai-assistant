import html
import logging
import re
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx


SCHEDULE_URL = "https://rasp.dmami.ru/site/group"
SCHEDULE_PAGE_URL = "https://rasp.dmami.ru/site/group?group={group}&session=0"
MOSCOW_TZ = ZoneInfo("Europe/Moscow")
MAX_RANGE_DAYS = 7
CACHE_TTL_SECONDS = 15 * 60
logger = logging.getLogger(__name__)

WEEKDAYS = (
    "понедельник", "вторник", "среда", "четверг",
    "пятница", "суббота", "воскресенье",
)

DAYTIME_LESSON_TIMES = {
    1: ("09:00", "10:30"),
    2: ("10:40", "12:10"),
    3: ("12:20", "13:50"),
    4: ("14:30", "16:00"),
    5: ("16:10", "17:40"),
    6: ("17:50", "19:20"),
    7: ("19:30", "21:00"),
}
EVENING_LESSON_TIMES = {
    **DAYTIME_LESSON_TIMES,
    6: ("18:20", "19:40"),
    7: ("19:50", "21:10"),
}

# Cache the semester grid to avoid repeatedly requesting the same group.
_schedule_cache: dict[str, tuple[float, dict]] = {}


class ScheduleError(Exception):
    """Raised when timetable data cannot be retrieved or understood."""


async def fetch_schedule(group: str, date_from: date, date_to: date) -> dict:
    """Fetch and cache a group's semester timetable from rasp.dmami.ru."""
    if date_to < date_from:
        raise ScheduleError("Дата окончания периода не может быть раньше даты начала.")
    if (date_to - date_from).days + 1 > MAX_RANGE_DAYS:
        raise ScheduleError(f"За один запрос можно получить не более {MAX_RANGE_DAYS} дней.")

    cached = _schedule_cache.get(group)
    now = time.monotonic()
    if cached and now - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]

    try:
        async with httpx.AsyncClient(
            timeout=20.0,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; MosPolytech-AI-Assistant/1.0)",
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://rasp.dmami.ru/",
            },
        ) as client:
            response = await client.get(
                SCHEDULE_URL,
                params={"group": group, "session": 0},
            )
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        logger.warning("rasp.dmami.ru returned HTTP %s for group %s", status, group)
        if status == 404:
            raise ScheduleError(f"Группа {group} не найдена в расписании.") from error
        raise ScheduleError(
            f"Сервис расписания вернул ошибку HTTP {status}. Попробуй позже."
        ) from error
    except httpx.TimeoutException as error:
        logger.warning("Timetable request timed out for group %s", group)
        raise ScheduleError(
            "Сервис расписания не ответил вовремя. Попробуй повторить запрос."
        ) from error
    except (httpx.HTTPError, ValueError) as error:
        logger.exception("Could not retrieve timetable for group %s", group)
        raise ScheduleError(
            "Не удалось связаться с сервисом расписания или разобрать его ответ."
        ) from error

    if not isinstance(data, dict) or data.get("status") != "ok":
        logger.error("Unexpected timetable response for group %s: %r", group, data)
        raise ScheduleError(
            f"Не удалось получить расписание группы {group}. "
            "Проверь номер группы и попробуй позже."
        )

    grid = data.get("grid")
    group_data = data.get("group")
    if not isinstance(grid, dict) or not isinstance(group_data, dict):
        logger.error("Timetable response has no grid/group for %s", group)
        raise ScheduleError("Сервис расписания вернул данные в неожиданном формате.")

    actual_group = str(group_data.get("title", "")).strip()
    if actual_group and actual_group != group:
        raise ScheduleError(
            f"Сервис вернул расписание группы {actual_group}, а не {group}."
        )

    _schedule_cache[group] = (now, data)
    return data


def format_schedule(
    data: dict,
    group: str,
    date_from: date,
    date_to: date,
    teacher_query: str | None = None,
) -> str:
    """Format the semester grid for the requested dates and optional teacher."""
    group_data = data.get("group") or {}
    times = EVENING_LESSON_TIMES if group_data.get("evening") else DAYTIME_LESSON_TIMES
    grid = data.get("grid") or {}
    title = f"📅 Расписание группы {group}"
    if teacher_query:
        title += f"\nПреподаватель: {_escape(teacher_query)}"
    lines = [title]

    current_date = date_from
    now = datetime.now(MOSCOW_TZ)
    found_teacher_lesson = False

    while current_date <= date_to:
        day_number = current_date.weekday() + 1
        day_grid = grid.get(str(day_number), {})
        if not isinstance(day_grid, dict):
            day_grid = {}

        day_lessons = []
        for pair, entries in day_grid.items():
            try:
                pair_number = int(pair)
            except (TypeError, ValueError):
                continue
            if not isinstance(entries, list):
                continue
            for lesson in entries:
                if not isinstance(lesson, dict) or not _lesson_is_active(lesson, current_date):
                    continue
                if teacher_query and not _teacher_matches(lesson, teacher_query):
                    continue

                # In the default today-and-tomorrow view, hide lessons
                # that have already ended today.
                if current_date == now.date() and date_from < date_to:
                    _, end = times.get(pair_number, ("", ""))
                    if end:
                        lesson_end = datetime.strptime(end, "%H:%M").time()
                        if lesson_end <= now.time():
                            continue

                day_lessons.append((pair_number, lesson))

        day_lessons.sort(key=lambda item: item[0])

        if day_lessons:
            day_title = f"\n<b>{current_date:%d.%m.%Y} ({WEEKDAYS[current_date.weekday()]})</b>"
            lines.append(day_title)

            for pair_number, lesson in day_lessons:
                found_teacher_lesson = True
                start, end = times.get(pair_number, ("—", "—"))
                subject = _escape(lesson.get("sbj") or "Название не указано")
                lesson_type = _escape(lesson.get("type") or "")
                lines.append(f"\n<b>{start}–{end}</b> · {subject}")
                if lesson_type:
                    lines.append(lesson_type)

                place = _get_place(lesson)
                if place:
                    lines.append(f"📍 {_escape(place)}")
                teachers = _get_teachers(lesson)
                if teachers:
                    lines.append("👤 " + _escape(", ".join(teachers)))

        current_date += timedelta(days=1)

    if len(lines) == 1:
        if teacher_query:
            lines.append(f"В выбранный период занятий преподавателя «{_escape(teacher_query)}» не найдено.")
        else:
            lines.append("На выбранный период занятий нет.")

    return "\n".join(lines)


def _teacher_matches(lesson: dict, query: str) -> bool:
    names = _get_teachers(lesson)
    query_tokens = _name_tokens(query)
    if not query_tokens:
        return False

    for name in names:
        name_tokens = _name_tokens(name)
        if all(
            any(_tokens_match(token, candidate) for candidate in name_tokens)
            for token in query_tokens
        ):
            return True
    return False


def _name_tokens(value: str) -> list[str]:
    value = value.lower().replace("ё", "е")
    return [token for token in re.findall(r"[а-яa-z-]+", value) if len(token) >= 3]


def _tokens_match(first: str, second: str) -> bool:
    # Prefix matching tolerates common Russian surname case endings:
    # "Джунковского" matches "Джунковский".
    if first == second:
        return True
    if min(len(first), len(second)) >= 7:
        return first[:7] == second[:7]
    return first.startswith(second) or second.startswith(first)


def _lesson_is_active(lesson: dict, target_date: date) -> bool:
    try:
        date_from = date.fromisoformat(lesson["df"])
        date_to = date.fromisoformat(lesson["dt"])
    except (KeyError, TypeError, ValueError):
        return False
    return date_from <= target_date <= date_to


def _get_teachers(lesson: dict) -> list[str]:
    teachers = lesson.get("teachers") or []
    names = [
        item.get("name")
        for item in teachers
        if isinstance(item, dict) and item.get("name")
    ]
    if names:
        return names
    teacher = lesson.get("teacher")
    return [str(teacher)] if teacher else []


def _get_place(lesson: dict) -> str:
    rooms = lesson.get("shortRooms") or []
    room_names = [str(room).strip() for room in rooms if str(room).strip()]

    if not room_names:
        for room in lesson.get("auditories") or []:
            if isinstance(room, dict) and room.get("title"):
                title = re.sub(r"<[^>]*>", "", str(room["title"]))
                title = html.unescape(title).strip()
                if title:
                    room_names.append(title)

    location = str(lesson.get("location") or "").strip()
    if room_names and location and location not in room_names:
        return f"{location}, {', '.join(room_names)}"
    if room_names:
        return ", ".join(room_names)
    return location


def _escape(value: str) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def default_date_range() -> tuple[date, date]:
    """Return today and tomorrow for the compact default timetable view."""
    today = datetime.now(MOSCOW_TZ).date()
    return today, today + timedelta(days=1)
