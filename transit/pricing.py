"""Автономная учебная модель. Длины дуг условные, цена не является тарифом перевозчика."""

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_CEILING, Decimal
from heapq import heappop, heappush

from .validation import Problem, choice, field, positive

# Двусторонние связи. Новый город можно добавить одной строкой.
LINKS = [
    ("Москва", "Владимир", 185),
    ("Владимир", "Нижний Новгород", 235),
    ("Нижний Новгород", "Казань", 390),
    ("Москва", "Рязань", 200),
    ("Рязань", "Пенза", 435),
    ("Пенза", "Самара", 410),
    ("Самара", "Казань", 360),
    ("Москва", "Тверь", 180),
    ("Тверь", "Великий Новгород", 360),
    ("Великий Новгород", "Санкт-Петербург", 190),
    ("Санкт-Петербург", "Псков", 290),
    ("Санкт-Петербург", "Петрозаводск", 430),
    ("Петрозаводск", "Мурманск", 940),
    ("Москва", "Ярославль", 265),
    ("Ярославль", "Вологда", 195),
    ("Вологда", "Архангельск", 790),
    ("Москва", "Смоленск", 400),
    ("Смоленск", "Брянск", 245),
    ("Москва", "Калуга", 185),
    ("Калуга", "Брянск", 220),
    ("Москва", "Тула", 190),
    ("Тула", "Воронеж", 345),
    ("Воронеж", "Ростов-на-Дону", 565),
    ("Ростов-на-Дону", "Краснодар", 275),
    ("Краснодар", "Сочи", 300),
    ("Краснодар", "Новороссийск", 155),
    ("Ростов-на-Дону", "Ставрополь", 345),
    ("Ставрополь", "Махачкала", 620),
    ("Воронеж", "Волгоград", 580),
    ("Волгоград", "Астрахань", 430),
    ("Волгоград", "Саратов", 385),
    ("Саратов", "Самара", 430),
    ("Пенза", "Саратов", 225),
    ("Волгоград", "Ростов-на-Дону", 465),
    ("Казань", "Уфа", 530),
    ("Самара", "Уфа", 465),
    ("Казань", "Ижевск", 390),
    ("Ижевск", "Пермь", 280),
    ("Пермь", "Екатеринбург", 365),
    ("Уфа", "Челябинск", 420),
    ("Челябинск", "Екатеринбург", 210),
    ("Екатеринбург", "Тюмень", 330),
    ("Тюмень", "Омск", 630),
    ("Тюмень", "Сургут", 795),
    ("Омск", "Новосибирск", 650),
    ("Новосибирск", "Томск", 265),
    ("Новосибирск", "Барнаул", 235),
    ("Новосибирск", "Кемерово", 260),
    ("Кемерово", "Красноярск", 530),
    ("Красноярск", "Иркутск", 1060),
    ("Иркутск", "Улан-Удэ", 455),
    ("Улан-Удэ", "Чита", 655),
    ("Чита", "Благовещенск", 1530),
    ("Благовещенск", "Хабаровск", 720),
    ("Хабаровск", "Владивосток", 760),
]
GRAPH = defaultdict(list)
for a, b, km in LINKS:
    GRAPH[a].append((b, km))
    GRAPH[b].append((a, km))


def key(name):
    return " ".join(name.casefold().replace("ё", "е").split())


CITIES = {key(name): name for name in sorted(GRAPH)}


def today():
    return datetime.now(timezone(timedelta(hours=3))).date()


def shortest_path(origin, destination):
    """Дейкстра. Очередь выбирает ближайший ещё не обработанный город."""
    queue = [(0, origin, [origin])]
    best = {origin: 0}
    while queue:
        distance, city, path = heappop(queue)
        if distance != best[city]:
            continue
        if city == destination:
            return distance, path
        for neighbor, length in GRAPH.get(city, []):
            candidate = distance + length
            if candidate < best.get(neighbor, float("inf")):
                best[neighbor] = candidate
                heappush(queue, (candidate, neighbor, path + [neighbor]))
    raise Problem(422, "Выберите города из списка или укажите расстояние вручную.")


def dimensions(data, weight_key="weight", volume_key="volume"):
    weight = data.get(weight_key)
    volume = data.get(volume_key)
    if not positive(weight) or weight > 100000:
        raise Problem(422, "Укажите целую массу от 1 до 100 000 кг.")
    if type(volume) not in (float, int) or not 0.01 <= volume <= 500:
        raise Problem(422, "Укажите объём от 0,01 до 500 м³.")
    if Decimal(str(volume)).as_tuple().exponent < -2:
        raise Problem(422, "Для объёма допустимы две цифры после запятой.")
    return weight, float(volume)


def calculate(data):
    start = field(data, "origin", "Откуда", 80)
    end = field(data, "destination", "Куда", 80)
    start = CITIES.get(key(start), start)
    end = CITIES.get(key(end), end)
    if key(start) == key(end):
        raise Problem(422, "Нужны два разных города.")
    manual = data.get("manual_km")
    if manual is not None:
        if not positive(manual) or manual > 30000:
            raise Problem(422, "Укажите целое расстояние от 1 до 30 000 км.")
        km, route = manual, [start, end]
    else:
        km, route = shortest_path(start, end)
    weight, volume = dimensions(data)
    tariff = choice(data.get("tariff", "standard"), ("standard", "express"), "Тариф")
    try:
        raw = data.get("departure")
        departure = date.fromisoformat(raw)
        if raw != departure.isoformat() or not 2000 <= departure.year <= 2099:
            raise ValueError
    except (ValueError, TypeError):
        raise Problem(422, "Нужна дата отправления в формате ГГГГ-ММ-ДД (2000–2099).") from None

    # Округление цены один раз, до целого рубля. Объёмный вес влияет только на цену.
    billable = max(
        weight, int((Decimal(str(volume)) * 200).to_integral_value(rounding=ROUND_CEILING))
    )
    base = Decimal(900) + km * (Decimal(12) + Decimal("0.018") * billable)
    express = tariff == "express"
    fare = base * (Decimal("1.25") if express else 1)
    price = int(fare.to_integral_value(rounding=ROUND_CEILING))
    daily_limit = 800 if express else 600
    days = (km + daily_limit - 1) // daily_limit
    arrival = departure + timedelta(days=days)
    return dict(
        origin=start,
        destination=end,
        weight=weight,
        volume=volume,
        tariff=tariff,
        manual_km=manual,
        distance=km,
        route=route,
        billable=billable,
        price=price,
        days=days,
        departure=departure.isoformat(),
        arrival=arrival.isoformat(),
    )
