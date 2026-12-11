"""Working-day arithmetic with Romanian public holidays (Codul Muncii, art. 139)."""

from datetime import date, timedelta
from functools import lru_cache


def orthodox_easter(year: int) -> date:
    a, b, c = year % 4, year % 7, year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month = (d + e + 114) // 31
    day = (d + e + 114) % 31 + 1
    return date(year, month, day) + timedelta(days=13)  # Julian to Gregorian, valid 1900-2099


@lru_cache(maxsize=32)
def public_holidays(year: int) -> dict[date, tuple[str, str, str]]:
    easter = orthodox_easter(year)
    pentecost = easter + timedelta(days=49)
    items = {
        date(year, 1, 1): ("Anul Nou", "New Year's Day", "Новый год"),
        date(year, 1, 2): ("A doua zi de Anul Nou", "Day after New Year", "Второй день Нового года"),
        date(year, 1, 6): ("Boboteaza", "Epiphany", "Крещение"),
        date(year, 1, 7): ("Sfântul Ioan Botezătorul", "Saint John the Baptist", "Собор Иоанна Крестителя"),
        date(year, 1, 24): ("Ziua Unirii Principatelor Române", "Union Day", "День объединения княжеств"),
        easter - timedelta(days=2): ("Vinerea Mare", "Orthodox Good Friday", "Страстная пятница"),
        easter: ("Paștele", "Orthodox Easter", "Пасха"),
        easter + timedelta(days=1): ("A doua zi de Paște", "Orthodox Easter Monday", "Второй день Пасхи"),
        date(year, 5, 1): ("Ziua Muncii", "Labour Day", "День труда"),
        date(year, 6, 1): ("Ziua Copilului", "Children's Day", "День защиты детей"),
        pentecost: ("Rusaliile", "Orthodox Pentecost", "Троица"),
        pentecost + timedelta(days=1): ("A doua zi de Rusalii", "Pentecost Monday", "Духов день"),
        date(year, 8, 15): ("Adormirea Maicii Domnului", "Assumption of Mary", "Успение Богородицы"),
        date(year, 11, 30): ("Sfântul Andrei", "Saint Andrew's Day", "День святого Андрея"),
        date(year, 12, 1): ("Ziua Națională a României", "National Day", "Национальный день Румынии"),
        date(year, 12, 25): ("Crăciunul", "Christmas Day", "Рождество"),
        date(year, 12, 26): ("A doua zi de Crăciun", "Second Day of Christmas", "Второй день Рождества"),
    }
    return items


def holiday_name(day: date) -> tuple[str, str, str] | None:
    return public_holidays(day.year).get(day)


def is_working_day(day: date) -> bool:
    return day.weekday() < 5 and holiday_name(day) is None


def iter_days(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def working_days(start: date, end: date) -> list[date]:
    return [d for d in iter_days(start, end) if is_working_day(d)]


def count_working_days(start: date, end: date) -> int:
    return len(working_days(start, end))


def holidays_between(start: date, end: date) -> list[dict]:
    out = []
    for d in iter_days(start, end):
        name = holiday_name(d)
        if name and d.weekday() < 5:
            out.append({"date": d.isoformat(), "name_ro": name[0], "name_en": name[1], "name_ru": name[2]})
    return out


def add_working_days(start: date, n: int) -> date:
    current = start
    added = 0
    while added < n:
        current += timedelta(days=1)
        if is_working_day(current):
            added += 1
    return current


def next_working_day(day: date) -> date:
    current = day
    while not is_working_day(current):
        current += timedelta(days=1)
    return current
