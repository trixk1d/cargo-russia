"""Демонстрационные рейсы. Все имена и заказы вымышлены."""

from datetime import datetime, timedelta, timezone

from .accounts import DEMO_EMAIL
from .deliveries import create, save_vehicle, transition
from .pricing import today


def seed(db):
    uid = db.execute(
        "INSERT INTO users(name,email,color) VALUES(?,?,0)", ("Сафиуллин Тимур", DEMO_EMAIL)
    ).lastrowid
    for model, plate, driver, capacity, space in [
        ("ГАЗель Next", "А 714 МК 77", "Иван Серов", 1500, 16),
        ("Валдай 8", "В 240 ТК 16", "Денис Крылов", 3500, 30),
        ("КамАЗ 4308", "Е 513 КА 52", "Артём Белов", 5500, 38),
        ("МАЗ 5340", "К 382 РМ 78", "Павел Козлов", 10000, 55),
        ("Volvo FH", "Т 610 ОМ 77", "Олег Савин", 20000, 90),
        ("MAN TGX", "М 908 ВС 66", "Александр Орлов", 20000, 96),
        ("ГАЗель Бизнес", "У 320 МА 23", "Алина Новикова", 1500, 12),
        ("КамАЗ 5490", "Н 221 АС 63", "Михаил Громов", 20000, 92),
    ]:
        save_vehicle(
            db, dict(model=model, plate=plate, driver=driver, capacity=capacity, space=space)
        )
    # Первые события создаются в прошлом. Отправки заданы относительно дня первого запуска.
    examples = [
        ("Томск", "Новосибирск", "Техноцентр", "Комплектующие", 640, 4.2, -6, 1, 3),
        ("Екатеринбург", "Тюмень", "Стройплюс", "Сухие смеси", 8000, 18, -5, 4, 3),
        ("Самара", "Уфа", "Мебель Град", "Корпусная мебель", 1200, 26, 2, 2, 1),
        ("Тула", "Воронеж", "Уют", "Текстиль", 450, 7, -4, 7, 3),
        ("Краснодар", "Сочи", "ЮгМаркет", "Посуда", 920, 10.5, 2, None, 0),
        ("Пермь", "Екатеринбург", "УралТех", "Станки", 12700, 32, -1, 6, 2),
        ("Казань", "Уфа", "Атлас", "Бумага", 3000, 15, 1, 3, 1),
        ("Омск", "Новосибирск", "Сибирь Пак", "Упаковка", 800, 23, -2, 2, 3),
        ("Москва", "Нижний Новгород", "Вектор", "Освещение", 780, 11, 0, 1, 2),
        ("Воронеж", "Ростов-на-Дону", "ДонСнаб", "Запчасти", 4600, 26, 3, None, 0),
        ("Санкт-Петербург", "Москва", "СеверТорг", "Бытовая техника", 7300, 46, -1, 5, 2),
        ("Москва", "Казань", "Волга Логистик", "Электроника", 1000, 4, 1, None, 0),
    ]
    for i, (start, end, customer, cargo, weight, volume, offset, vid, stage) in enumerate(
        examples, 1
    ):
        instant = datetime.now(timezone.utc) - timedelta(hours=13 - i)
        data = dict(
            origin=start,
            destination=end,
            customer=customer,
            cargo=cargo,
            weight=weight,
            volume=volume,
            departure=(today() + timedelta(days=offset)).isoformat(),
            tariff="express" if i in (4, 9, 10) else "standard",
        )
        if i == 12:
            data.update(pickup="Склад 1, ворота 3", dropoff="Терминал 2, зона приёмки")
        order = create(db, data, uid, instant.isoformat())
        for n, status in enumerate(("assigned", "road", "delivered")[:stage], 1):
            order = transition(
                db,
                order["id"],
                dict(status=status, vehicle_id=vid, version=order["version"]),
                uid,
                (instant + timedelta(minutes=10 * n)).isoformat(),
            )
