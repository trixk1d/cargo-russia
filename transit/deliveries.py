"""Жизненный цикл рейса. Все изменения выполняются в транзакции HTTP-запроса."""

import csv
import json
import re
import secrets
from io import StringIO

from . import pricing
from .database import now
from .validation import Problem, field, positive

STATUS = {
    "new": "Новая",
    "assigned": "Назначена",
    "road": "В пути",
    "delivered": "Доставлена",
    "cancelled": "Отменена",
}
TRANSITIONS = {
    "new": {"assigned", "cancelled"},
    "assigned": {"new", "road", "cancelled"},
    "road": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}
FIELDS = {
    "customer",
    "phone",
    "pickup",
    "dropoff",
    "cargo",
    "origin",
    "destination",
    "weight",
    "volume",
    "tariff",
    "departure",
    "manual_km",
}
BASE_QUERY = """SELECT o.*, v.model, v.plate, v.driver, u.name AS author
               FROM orders o LEFT JOIN vehicles v ON v.id=o.vehicle_id
               JOIN users u ON u.id=o.author_id"""


def validate_version(row, data):
    if not positive(data.get("version")):
        raise Problem(422, "Укажите номер версии.")
    if data["version"] != row["version"]:
        raise Problem(
            409,
            "Другой диспетчер уже сохранил изменения. Обновите данные и откройте запись заново.",
        )


def vehicle(db, vid):
    row = db.execute(
        "SELECT id,model,plate,driver,capacity,space,version FROM vehicles WHERE id=?", (vid,)
    ).fetchone()
    if not row:
        raise Problem(404, "Машина не найдена.")
    return dict(row)


def save_vehicle(db, data, vid=None):
    if vid is not None:
        old = vehicle(db, vid)
        validate_version(old, data)
        if db.execute("SELECT 1 FROM orders WHERE vehicle_id=?", (vid,)).fetchone():
            raise Problem(
                409, "Машина уже указана в рейсе. Для сохранения истории создайте отдельную запись."
            )
        data = {**old, **data}
    model = field(data, "model", "Модель", 55)
    plate = re.sub(r"\s+", "", field(data, "plate", "Номер", 18)).upper()
    if not re.fullmatch(r"[А-ЯA-Z0-9-]{4,14}", plate):
        raise Problem(422, "Проверьте номер автомобиля.")
    driver = field(data, "driver", "Водитель", 70)
    capacity, space = pricing.dimensions(data, "capacity", "space")
    # Одинаково выглядящие символы госномера сводим к кириллице.
    plate = plate.translate(str.maketrans("ABEKMHOPCTYX", "АВЕКМНОРСТУХ"))
    if db.execute("SELECT 1 FROM vehicles WHERE plate=? AND id<>?", (plate, vid or 0)).fetchone():
        raise Problem(409, "Машина с таким номером уже есть в автопарке.")
    values = (model, plate, driver, pricing.key(driver), capacity, space)
    if vid is None:
        vid = db.execute(
            """INSERT INTO vehicles(model,plate,driver,driver_key,capacity,space)
                          VALUES (?,?,?,?,?,?)""",
            values,
        ).lastrowid
    else:
        db.execute(
            """UPDATE vehicles SET model=?,plate=?,driver=?,driver_key=?,capacity=?,
                      space=?,version=version+1 WHERE id=?""",
            (*values, vid),
        )
    return vehicle(db, vid)


def delete_vehicle(db, vid, data):
    validate_version(vehicle(db, vid), data)
    if db.execute("SELECT 1 FROM orders WHERE vehicle_id=?", (vid,)).fetchone():
        raise Problem(409, "Машина присутствует в истории рейсов.")
    db.execute("DELETE FROM vehicles WHERE id=?", (vid,))
    return {"deleted": vid}


def availability(db, order, truck):
    if truck["capacity"] < order["weight"]:
        return "Не хватает грузоподъёмности"
    if truck["space"] < order["volume"]:
        return "Не хватает объёма кузова"
    # День загрузки и день выгрузки включены в период бронирования.
    conflict = db.execute(
        """SELECT o.id, o.vehicle_id FROM orders o
              JOIN vehicles v ON v.id=o.vehicle_id
              WHERE o.status IN ('assigned','road') AND o.id<>?
              AND (o.vehicle_id=? OR v.driver_key=?)
              AND o.departure<=? AND o.arrival>=?
              LIMIT 1""",
        (
            order["id"],
            truck["id"],
            pricing.key(truck["driver"]),
            order["arrival"],
            order["departure"],
        ),
    ).fetchone()
    if conflict:
        who = "Машина занята" if conflict["vehicle_id"] == truck["id"] else "Водитель занят"
        return f"{who} в рейсе ТР-{conflict['id']:04d}"
    return ""


def fleet(db, order=None):
    rows = db.execute("""SELECT v.id,v.model,v.plate,v.driver,v.capacity,v.space,v.version,
                      COUNT(o.id) AS uses,
                      SUM(CASE WHEN o.status IN ('assigned','road') THEN 1 ELSE 0 END) AS active
                      FROM vehicles v LEFT JOIN orders o ON v.id=o.vehicle_id
                      GROUP BY v.id ORDER BY v.capacity,v.id""")
    result = []
    for row in rows:
        truck = dict(row)
        if order:
            truck["reason"] = availability(db, order, truck)
        result.append(truck)
    return result


def validated(data):
    extra = set(data) - FIELDS - {"version"}
    if extra:
        raise Problem(422, "Присланы поля, которые нельзя изменить через эту форму.")
    values = pricing.calculate(data)
    for k, label, limit in (
        ("customer", "Заказчик", 90),
        ("cargo", "Груз", 110),
        ("phone", "Телефон", 25),
        ("pickup", "Адрес погрузки", 140),
        ("dropoff", "Адрес выгрузки", 140),
    ):
        values[k] = field(data, k, label, limit, required=k in ("cargo", "customer"))
    phone = values["phone"]
    if phone and (
        not re.fullmatch(r"\+?[\d ()-]+", phone) or not 10 <= len(re.sub(r"\D", "", phone)) <= 15
    ):
        raise Problem(422, "Проверьте телефон или оставьте поле пустым.")
    values["route"] = json.dumps(values["route"], ensure_ascii=False)
    return values


def unpack(row):
    item = dict(row)
    item["route"] = json.loads(item["route"])
    item["number"] = f"ТР-{item['id']:04d}"
    return item


def get_order(db, oid):
    row = db.execute(BASE_QUERY + " WHERE o.id=?", (oid,)).fetchone()
    if not row:
        raise Problem(404, "Заявка не найдена.")
    return unpack(row)


def details(db, oid):
    order = get_order(db, oid)
    order["events"] = [
        dict(r)
        for r in db.execute(
            """SELECT e.kind,e.body,e.created,u.name
        FROM events e JOIN users u ON u.id=e.user_id WHERE e.order_id=? ORDER BY e.id DESC""",
            (oid,),
        )
    ]
    if order["status"] == "new":
        order["choices"] = fleet(db, order)
    return order


def track(db, code):
    row = db.execute(
        """SELECT origin,destination,departure,arrival,status,route,updated
                      FROM orders WHERE tracking=?""",
        (code.upper(),),
    ).fetchone()
    if not row:
        raise Problem(404, "Проверьте код отслеживания.")
    result = dict(row)
    result["route"] = json.loads(result["route"])
    return result


def event(db, oid, uid, kind, body, time=None):
    db.execute(
        "INSERT INTO events(order_id,user_id,kind,body,created) VALUES(?,?,?,?,?)",
        (oid, uid, kind, body, time or now()),
    )


def create(db, data, uid, time=None):
    values = validated(data)
    stamp = time or now()
    values.update(
        created=stamp, updated=stamp, author_id=uid, tracking=secrets.token_hex(8).upper()
    )
    # Имена полей формируются сервером, значения передаются через параметры SQL.
    cols = ",".join(values)
    marks = ",".join("?" for _ in values)
    oid = db.execute(
        f"INSERT INTO orders({cols}) VALUES({marks})", tuple(values.values())
    ).lastrowid
    event(db, oid, uid, "created", "Заявка создана", stamp)
    return get_order(db, oid)


def update(db, oid, data, uid):
    old = get_order(db, oid)
    validate_version(old, data)
    if old["status"] != "new":
        raise Problem(
            409,
            "Менять параметры можно только у новой заявки. При необходимости снимите назначение.",
        )
    fields = {k: old[k] for k in FIELDS}
    values = validated({**fields, **data})
    cols = ",".join(f"{k}=?" for k in values)
    db.execute(
        f"UPDATE orders SET {cols}, updated=?, version=version+1 WHERE id=?",
        (*values.values(), now(), oid),
    )
    event(db, oid, uid, "edit", "Данные заявки обновлены. Стоимость пересчитана.")
    return get_order(db, oid)


def transition(db, oid, data, uid, time=None):
    order = get_order(db, oid)
    validate_version(order, data)
    dest = data.get("status")
    if not isinstance(dest, str) or dest not in STATUS:
        raise Problem(422, "Неизвестный статус.")
    if dest not in TRANSITIONS[order["status"]]:
        raise Problem(409, "Такой переход статуса невозможен.")
    vid = order["vehicle_id"]
    message = {
        "new": "Назначение снято",
        "road": "Машина вышла в рейс",
        "delivered": "Груз доставлен",
        "cancelled": "Заявка отменена",
    }.get(dest)
    if dest == "assigned":
        vid = data.get("vehicle_id")
        if not positive(vid):
            raise Problem(422, "Выберите машину.")
        truck = vehicle(db, vid)
        reason = availability(db, order, truck)
        if reason:
            raise Problem(409, reason)
        message = f"Назначена машина {truck['plate']}. Водитель {truck['driver']}"
    elif dest == "new":
        vid = None
    elif dest == "road":
        # Если предыдущий рейс задержан, не выпускаем ту же машину/водителя повторно.
        truck = vehicle(db, vid)
        if db.execute(
            """SELECT 1 FROM orders o JOIN vehicles v ON o.vehicle_id=v.id
                     WHERE o.status='road' AND (v.id=? OR v.driver_key=?)""",
            (vid, pricing.key(truck["driver"])),
        ).fetchone():
            raise Problem(409, "Машина или водитель ещё в пути. Завершите предыдущую доставку.")
    stamp = time or now()
    db.execute(
        "UPDATE orders SET status=?,vehicle_id=?,updated=?,version=version+1 WHERE id=?",
        (dest, vid, stamp, oid),
    )
    event(db, oid, uid, dest, message, stamp)
    return get_order(db, oid)


def comment(db, oid, data, uid):
    get_order(db, oid)
    event(db, oid, uid, "comment", field(data, "body", "Комментарий", 1000))
    return {"ok": True}


def remove(db, oid, data):
    order = get_order(db, oid)
    validate_version(order, data)
    if order["status"] not in ("new", "cancelled"):
        raise Problem(409, "Удалить можно только новую или отменённую заявку.")
    db.execute("DELETE FROM orders WHERE id=?", (oid,))
    return {"deleted": oid}


def orders(db, filters):
    sql = BASE_QUERY + " WHERE 1=1"
    values = []
    for k in ("status", "tariff", "vehicle_id", "id"):
        if filters.get(k):
            sql += f" AND o.{k}=?"
            values.append(filters[k])
    q = pricing.key(filters.get("q", ""))
    if q:
        db.create_function("fold", 1, pricing.key)
        sql += """ AND instr(fold(printf('ТР-%04d ',o.id)||o.origin||' '||o.destination||
          ' '||o.customer||' '||o.cargo||' '||o.tracking||' '||coalesce(v.plate,'')||
          ' '||coalesce(v.driver,'')),?)>0"""
        values.append(q)
    return [unpack(r) for r in db.execute(sql + " ORDER BY o.updated DESC,o.id DESC", values)]


def dashboard(db, query):
    return {
        "orders": orders(db, query),
        "vehicles": fleet(db),
        "cities": list(pricing.CITIES.values()),
        "today": pricing.today().isoformat(),
    }


def export_csv(db, query):
    out = StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(
        [
            "Заявка",
            "Заказчик",
            "Откуда",
            "Куда",
            "Груз",
            "Масса, кг",
            "Объём, м³",
            "Км",
            "Погрузка",
            "Доставка",
            "Статус",
            "Машина",
            "Водитель",
            "Стоимость, руб.",
        ]
    )

    def safe(cell):
        text = str(cell)
        return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text

    for o in orders(db, query):
        writer.writerow(
            map(
                safe,
                [
                    o["number"],
                    o["customer"],
                    o["origin"],
                    o["destination"],
                    o["cargo"],
                    o["weight"],
                    str(o["volume"]).replace(".", ","),
                    o["distance"],
                    o["departure"],
                    o["arrival"],
                    STATUS[o["status"]],
                    o["plate"] or "",
                    o["driver"] or "",
                    o["price"],
                ],
            )
        )
    return out.getvalue().encode("utf-8-sig")
