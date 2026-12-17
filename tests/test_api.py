"""Интеграционные тесты через HTTP. База каждого теста живёт во временной папке."""

import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from transit.database import initialize
from transit.pricing import CITIES, shortest_path
from transit.server import Handler, create_server

ORDER = dict(
    origin="Москва",
    destination="Казань",
    weight=1000,
    volume=4,
    departure="2040-01-01",
    customer="Учебный заказчик",
    cargo="Тестовый груз",
)
TRUCK = dict(model="Тестовая", plate="А001КТ77", driver="Тест Водителя", capacity=1500, space=12)
ACCOUNT = {"email": "qa@example.test", "password": "for-tests-only", "name": "Иван Примеров"}


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = Path(cls.tmp.name) / "test.sqlite3"
        cls.server = create_server(cls.db, 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.logs = patch.object(Handler, "log_message", lambda *args: None)
        cls.logs.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.logs.stop()
        cls.tmp.cleanup()

    def setUp(self):
        self.cookie = ""
        self.db = Path(self.tmp.name) / (self._testMethodName + ".sqlite3")
        initialize(self.db)
        self.server.db_path = self.db
        self.request("POST", "/api/demo", {})

    def send(self, method, path, body=None, headers=None):
        client = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        default = {"Cookie": self.cookie, "Content-Type": "application/json"}
        raw = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
        try:
            client.request(method, path, raw, {**default, **(headers or {})})
            resp = client.getresponse()
            result = resp.read()
            if "Set-Cookie" in resp.headers:
                self.cookie = resp.headers["Set-Cookie"].split(";")[0]
            if resp.headers.get_content_type() == "application/json":
                result = json.loads(result)
            return resp.status, result
        finally:
            client.close()

    def request(self, method, path, body=None, status=200, **headers):
        code, result = self.send(method, path, body, headers)
        self.assertEqual(code, status, result)
        return result

    def add(self, **fields):
        row = self.request("POST", "/api/orders", {**ORDER, **fields}, 201)
        return "/api/orders/" + str(row["id"])

    def truck(self, **fields):
        return self.request("POST", "/api/vehicles", {**TRUCK, **fields}, 201)["id"]

    def move(self, path, stage, version, vid=None, code=200):
        return self.request(
            "PATCH", path + "/status", dict(status=stage, version=version, vehicle_id=vid), code
        )

    def test_assets_and_health(self):
        for url in (
            "/",
            "/app.js",
            "/style.css",
            "/icons.svg",
            "/mark.svg",
            "/regular.woff",
            "/bold.woff",
        ):
            self.assertTrue(self.request("GET", url))
        self.assertEqual(self.request("GET", "/api/health")["database"], "sqlite")
        self.request("GET", "/data/demo.sqlite3", status=404)

    def test_demo_once(self):
        initialize(self.db)
        data = self.request("GET", "/api/orders")
        self.assertEqual((len(data["orders"]), len(data["vehicles"])), (12, 8))

    def test_empty_base_login_logout(self):
        db = self.db.with_name("empty.sqlite3")
        initialize(db, demo=False)
        self.server.db_path = db
        self.request("POST", "/api/demo", {}, 403)
        self.request("POST", "/api/register", ACCOUNT, 201)
        self.assertEqual(self.request("GET", "/api/orders")["orders"], [])
        self.request("POST", "/api/register", ACCOUNT, 409)
        token = self.cookie
        self.request("POST", "/api/logout", {})
        self.cookie = token
        self.request("GET", "/api/orders", status=401)
        self.request("POST", "/api/login", dict(ACCOUNT, password="wrong-pass"), 401)
        self.assertEqual(
            self.request("POST", "/api/login", ACCOUNT)["user"]["name"], ACCOUNT["name"]
        )

    def test_example_moscow_kazan(self):
        row = self.request("POST", "/api/quote", ORDER)
        self.assertEqual(row["route"], ["Москва", "Владимир", "Нижний Новгород", "Казань"])
        self.assertEqual((row["distance"], row["days"], row["price"]), (810, 2, 25200))
        self.assertEqual(row["arrival"], "2040-01-03")

    def test_all_cities_reachable_in_both_directions(self):
        self.assertEqual(len(CITIES), 49)
        for city in CITIES.values():
            self.assertEqual(shortest_path("Москва", city)[0], shortest_path(city, "Москва")[0])

    def test_volume_and_express(self):
        calc = self.request(
            "POST", "/api/quote", dict(ORDER, volume=10, tariff="express", manual_km=700)
        )
        self.assertEqual((calc["billable"], calc["price"], calc["days"]), (2000, 43125, 1))

    def test_manual_distance(self):
        row = dict(ORDER, destination="Киров")
        self.request("POST", "/api/quote", row, 422)
        quote = self.request("POST", "/api/quote", dict(row, manual_km=955))
        self.assertEqual(quote["route"], ["Москва", "Киров"])

    def test_invalid_input(self):
        for k, v in [
            ("destination", " мОСКВа "),
            ("weight", 0),
            ("weight", True),
            ("volume", 0.001),
            ("volume", -10),
            ("manual_km", 0),
            ("departure", "2031-02-29"),
            ("tariff", "VIP"),
            ("price", 5),
            ("customer", ""),
            ("phone", "abc"),
        ]:
            with self.subTest(field=k, value=v):
                self.request("POST", "/api/orders", {**ORDER, k: v}, 422)

    def test_vehicle_management(self):
        vid = self.truck()
        self.request("POST", "/api/vehicles", dict(TRUCK, plate="A 001 KT 77"), 409)
        url = "/api/vehicles/" + str(vid)
        self.assertEqual(
            self.request("PATCH", url, {"version": 1, "capacity": 999})["capacity"], 999
        )
        self.request("DELETE", url, {"version": 1}, 409)
        self.request("DELETE", url, {"version": 2})
        self.request("DELETE", url, {"version": 2}, 404)

    def test_update_price_and_version(self):
        url = self.add()
        result = self.request("PATCH", url, dict(version=1, weight=2000))
        self.assertEqual(result["price"], 39780)
        self.request("PATCH", url, dict(version=1, cargo="Устарело"), 409)
        self.request("DELETE", url, dict(version=1), 409)
        self.assertEqual(self.request("GET", url)["cargo"], ORDER["cargo"])

    def test_full_delivery_and_history(self):
        url = self.add()
        self.move(url, "assigned", 1, self.truck())
        self.request("PATCH", url, dict(version=2, weight=700), 409)
        self.move(url, "road", 2)
        self.move(url, "delivered", 3)
        self.request("DELETE", url, {"version": 4}, 409)
        result = self.request("GET", url)
        self.assertEqual(result["status"], "delivered")
        self.assertEqual(
            [x["kind"] for x in result["events"]], ["delivered", "road", "assigned", "created"]
        )

    def test_invalid_transition(self):
        url = self.add()
        self.move(url, "road", 1, code=409)
        self.move(url, "delivered", 1, code=409)
        self.move(url, "assigned", 1, code=422)
        self.move(url, "assigned", 1, 999999, 404)
        self.assertEqual(len(self.request("GET", url)["events"]), 1)

    def test_actual_weight_and_space(self):
        vid = self.truck()
        self.move(self.add(weight=1501), "assigned", 1, vid, 409)
        self.move(self.add(volume=12.1), "assigned", 1, vid, 409)
        self.move(self.add(weight=1500, volume=12), "assigned", 1, vid)

    def test_overlap_includes_unloading_day(self):
        vid = self.truck()
        self.move(self.add(), "assigned", 1, vid)
        self.move(self.add(departure="2040-01-03"), "assigned", 1, vid, 409)
        self.move(self.add(departure="2040-01-04"), "assigned", 1, vid)

    def test_same_driver_other_truck(self):
        first = self.truck()
        second = self.truck(plate="Н117МК77", driver="ТЕСТ   водителя")
        self.move(self.add(), "assigned", 1, first)
        result = self.move(self.add(), "assigned", 1, second, 409)
        self.assertIn("Водитель", result["error"])

    def test_delayed_vehicle(self):
        vid = self.truck()
        a = self.add()
        b = self.add(departure="2040-01-05")
        self.move(a, "assigned", 1, vid)
        self.move(b, "assigned", 1, vid)
        self.move(a, "road", 2)
        self.move(b, "road", 2, code=409)
        self.move(a, "delivered", 3)
        self.move(b, "road", 2)

    def test_simultaneous_booking(self):
        vid = self.truck()
        urls = [self.add(), self.add()]

        def reserve(url):
            return self.send(
                "PATCH", url + "/status", dict(status="assigned", version=1, vehicle_id=vid)
            )[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(reserve, urls))
        self.assertEqual(sorted(codes), [200, 409])
        self.assertEqual(sum(len(self.request("GET", u)["events"]) for u in urls), 3)

    def test_cancel_releases_vehicle(self):
        url = self.add()
        vid = self.truck()
        self.move(url, "assigned", 1, vid)
        self.request("DELETE", "/api/vehicles/" + str(vid), {"version": 1}, 409)
        self.move(url, "cancelled", 2)
        self.move(self.add(), "assigned", 1, vid)
        self.request("DELETE", url, {"version": 3})
        self.request("GET", url, status=404)

    def test_tracking_limits_visible_fields(self):
        url = self.add(phone="+7 000 000 00 00")
        self.request("POST", url + "/comments", {"body": "Внутренний комментарий"}, 201)
        row = self.request("GET", url)
        self.assertEqual(row["events"][0]["kind"], "comment")
        self.cookie = ""
        public = self.request("GET", "/api/track/" + row["tracking"])
        self.assertEqual(
            set(public),
            {"origin", "destination", "departure", "arrival", "status", "route", "updated"},
        )
        self.request("GET", url, status=401)

    def test_search_and_csv(self):
        self.add(customer="=1+1")
        q = "?" + urlencode({"q": "ТЕСТОВЫЙ ГРУЗ", "status": "new"})
        self.assertEqual(len(self.request("GET", "/api/orders" + q)["orders"]), 1)
        export = self.request("GET", "/api/export.csv" + q).decode("utf-8-sig")
        self.assertIn(";'=1+1;", export)
        self.assertNotIn("ТР-0012", export)

    def test_bad_request(self):
        self.request("POST", "/api/orders", b"{", 400)
        self.request("POST", "/api/orders", [], 400)
        self.request("POST", "/api/orders", {}, 415, **{"Content-Type": "text/plain"})
        self.request("GET", "/api/orders", status=403, Origin="http://example.test")


if __name__ == "__main__":
    unittest.main()
