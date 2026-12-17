CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL, email TEXT UNIQUE NOT NULL COLLATE NOCASE,
    password TEXT, color INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    digest TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
-- Одна запись автопарка объединяет машину и закреплённого за ней водителя.
CREATE TABLE IF NOT EXISTS vehicles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model TEXT NOT NULL, plate TEXT UNIQUE NOT NULL, driver TEXT NOT NULL,
    driver_key TEXT NOT NULL, capacity INTEGER NOT NULL CHECK(capacity>0),
    space REAL NOT NULL CHECK(space>0),
    version INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tracking TEXT NOT NULL UNIQUE,
    customer TEXT NOT NULL, phone TEXT NOT NULL,
    origin TEXT NOT NULL, destination TEXT NOT NULL,
    pickup TEXT NOT NULL, dropoff TEXT NOT NULL, cargo TEXT NOT NULL,
    weight INTEGER NOT NULL CHECK(weight>0),
    volume REAL NOT NULL CHECK(volume>0),
    tariff TEXT NOT NULL CHECK(tariff IN ('standard','express')),
    manual_km INTEGER, distance INTEGER NOT NULL, route TEXT NOT NULL,
    billable INTEGER NOT NULL, price INTEGER NOT NULL, days INTEGER NOT NULL,
    departure TEXT NOT NULL, arrival TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new','assigned','road','delivered','cancelled')),
    vehicle_id INTEGER REFERENCES vehicles(id) ON DELETE RESTRICT,
    author_id INTEGER NOT NULL REFERENCES users(id),
    created TEXT NOT NULL, updated TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
    CHECK(origin<>destination), CHECK(arrival>=departure),
    CHECK(status IN ('new','cancelled') OR vehicle_id IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_order ON events(order_id);
CREATE INDEX IF NOT EXISTS idx_reservations ON orders(vehicle_id,status,departure,arrival);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status,updated);
