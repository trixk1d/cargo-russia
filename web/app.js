"use strict";
const $ = (s) => document.querySelector(s),
  modal = $("#modal");
const S = {
  user: null,
  demo: false,
  page: "orders",
  orders: [],
  vehicles: [],
  cities: [],
  today: "",
  filters: {},
  current: null,
  quote: null,
  online: true,
};
const tabs = {
  orders: ["Перевозки", "Package"],
  fleet: ["Автопарк", "Truck"],
  quote: ["Калькулятор", "Calculator"],
  stats: ["Статистика", "ChartColumn"],
};
const stages = {
  new: ["Новая", "Новые заявки", "ClipboardList"],
  assigned: ["Назначена", "Назначены", "CalendarClock"],
  road: ["В пути", "В пути", "Truck"],
  delivered: ["Доставлена", "Доставлены", "PackageCheck"],
  cancelled: ["Отменена", "Отменены", "CircleX"],
};
const tariffs = { standard: "Стандарт", express: "Экспресс" };
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch],
  );
const icon = (name, size = 18) =>
  `<svg class="icon" width="${size}" height="${size}" aria-hidden="true"><use href="/icons.svg#${name}"></use></svg>`;
const brand = `<div class="brand"><img src="/mark.svg" alt="" width="34" height="34">Транзит</div>`;
const fmt = (x) => Number(x).toLocaleString("ru-RU");
const money = (x) => fmt(x) + " ₽";
const date = (s, year = false) =>
  new Date(s + "T12:00:00")
    .toLocaleDateString("ru-RU", { day: "numeric", month: "short", year: year ? "numeric" : undefined })
    .replaceAll(".", "")
    .replace(" г", "");
const moment = (s) =>
  new Date(s).toLocaleString("ru-RU", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Europe/Moscow",
  });
const btn = (a, t, g, id = "", cls = "ghost", size = 18) =>
  `<button type="button" class="${cls}" data-a="${a}" data-id="${id}" title="${esc(t)}" aria-label="${esc(t)}">${icon(g, size)}</button>`;
const button = (a, t, g, id = "", cls = "secondary") =>
  `<button type="button" class="${cls}" data-a="${a}" data-id="${id}">${g ? icon(g) : ""}${esc(t)}</button>`;
const badge = (s) => `<span class="badge ${s}"><i></i>${stages[s][0]}</span>`;
const options = (items, current, all = "") =>
  (all ? `<option value="">${esc(all)}</option>` : "") +
  Object.entries(items)
    .map(([v, t]) => `<option value="${esc(v)}" ${current === v ? "selected" : ""}>${esc(t)}</option>`)
    .join("");
const initial = (u) =>
  esc(
    u.name
      .split(/\s+/)
      .slice(0, 2)
      .map((p) => p.charAt(0))
      .join("")
      .toUpperCase(),
  );
let timeout,
  quoteTimer,
  quoteRun = 0;

function showMessage(message) {
  clearTimeout(timeout);
  const t = $("#toast");
  t.innerHTML = icon("CircleCheck") + esc(message);
  t.hidden = false;
  timeout = setTimeout(() => (t.hidden = true), 3200);
}
function report(error) {
  const el = modal.open ? $("#modal .error") : $("#auth .error") || $("#panel .error");
  if (el) {
    el.textContent = error.message;
    el.scrollIntoView({ block: "nearest" });
  } else showMessage(error.message);
}
function online(ok) {
  S.online = ok;
  const b = $("#online");
  if (b) {
    b.classList.toggle("offline", !ok);
    b.title = ok ? "Сервер подключён. Обновить данные" : "Нет соединения. Повторить";
  }
}
async function api(url, method = "GET", data) {
  let response;
  try {
    response = await fetch("/api/" + url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: data === undefined ? undefined : JSON.stringify(data),
    });
  } catch {
    online(false);
    throw Error("Нет связи с сервером. Проверьте запуск python app.py и обновите страницу.");
  }
  online(response.status < 500);
  const result = await response.json();
  if (!response.ok) {
    if (response.status === 401 && S.user) {
      S.user = null;
      closeModal();
      auth();
    }
    throw Error(result.error || "Ошибка сервера");
  }
  return result;
}
function auth(register = false) {
  $("#app").hidden = true;
  $("#auth").hidden = false;
  $("#auth").innerHTML =
    `<form id="login" data-mode="${register ? "register" : "login"}" class="login stack">${brand}
 <h1>${register ? "Регистрация" : "Вход диспетчера"}</h1>
 ${register ? '<label>Имя и фамилия<input name="name" autocomplete="name" maxlength="50" required></label>' : ""}
 <label>Электронная почта<input type="email" name="email" autocomplete="email" maxlength="120" required></label>
 <label>Пароль<input type="password" name="password" placeholder="Минимум 8 символов" minlength="8" maxlength="128" autocomplete="${register ? "new" : "current"}-password" required></label>
 <p class="error" role="alert"></p>
 <button class="primary">${register ? "Создать аккаунт" : "Войти"}</button>
 ${S.demo ? button("demo", "Открыть демо", "ArrowRight") : ""}
 ${button(register ? "login" : "register", register ? "Уже есть аккаунт" : "Зарегистрироваться", null, "", "link")}
 ${button("track", "Отследить груз", "PackageSearch", "", "link")}</form>`;
}
async function start() {
  if (location.hash.startsWith("#track/")) {
    $("#auth").hidden = false;
    $("#auth").innerHTML =
      `<div class="login stack">${brand}<div id="trackBox"></div><p class="error"></p><a href="/">В диспетчерскую</a></div>`;
    const token = location.hash.slice(7);
    $("#trackBox").innerHTML = trackingCard(await api("track/" + encodeURIComponent(token)));
    return;
  }
  const login = await api("session");
  S.user = login.user;
  S.demo = login.demo;
  if (!S.user && S.demo && !localStorage.trLoggedOut) S.user = (await api("demo", "POST", {})).user;
  if (!S.user) return auth(!S.demo && !localStorage.trLoggedOut);
  $("#auth").innerHTML = "";
  $("#auth").hidden = true;
  $("#app").hidden = false;
  await load();
  if (/^#order-\d+$/.test(location.hash)) await openOrder(+location.hash.slice(7));
}
async function load() {
  const data = await api("orders");
  Object.assign(S, data);
  $("#cities").innerHTML = S.cities.map((city) => `<option value="${esc(city)}"></option>`).join("");
  render();
}
function render() {
  const u = S.user;
  $("#header").innerHTML = `${brand}<nav>${Object.entries(tabs)
    .map(([k, [title, g]]) => button("nav", title, g, k, S.page === k ? "active" : ""))
    .join("")}</nav>
 <div class="util">${btn("track", "Отследить груз", "PackageSearch")}${btn("help", "Справка", "CircleHelp")}<button id="online" data-a="refresh" aria-label="Обновить">${icon("RefreshCw", 17)}<i></i></button></div>
 <div class="profile"><span class="avatar">${initial(u)}</span><div><b>${esc(u.name)}</b><small>${u.email === "demo@transit.test" ? "Диспетчер · Демо" : "Диспетчер"}</small></div>
 ${btn("logout", "Выйти", "LogOut", "", "ghost", 17)}</div>`;
  online(S.online);
  const titles = { orders: "Перевозки", fleet: "Автопарк", quote: "Расчёт доставки", stats: "Статистика" };
  const counts = { orders: S.orders.length, fleet: S.vehicles.length };
  $("#heading").innerHTML =
    `<h1>${titles[S.page]}</h1>${counts[S.page] !== undefined ? `<span class="count">${counts[S.page]}</span>` : ""}<div class="grow"></div>
 ${S.page === "fleet" ? button("truck", "Добавить машину", "Plus", "", "primary") : S.page === "quote" ? "" : button("new", "Новая заявка", "Plus", "", "primary")}`;
  $("#metrics").innerHTML = "";
  if (S.page === "orders") ordersView();
  if (S.page === "fleet") fleetView();
  if (S.page === "quote") calculator();
  if (S.page === "stats") stats();
}
function metrics() {
  $("#metrics").innerHTML = Object.entries(stages)
    .slice(0, 4)
    .map(([k, [one, label, g]]) => {
      const n = S.orders.filter((o) => o.status === k).length;
      return `<button class="metric ${k} ${S.filters.status === k ? "selected" : ""}" data-a="filter-status" data-id="${k}" aria-pressed="${S.filters.status === k}"><span class="metric-icon">${icon(g, 23)}</span><div><span>${label}</span><b>${n}</b></div>${icon("ArrowUpRight", 17)}</button>`;
    })
    .join("");
}
function ordersView() {
  metrics();
  $("#panel").innerHTML = `<div class="surface">
 <div class="tools"><div class="search">${icon("Search", 18)}<input type="search" id="search" aria-label="Поиск" placeholder="Номер, город, заказчик или груз" value="${esc(S.filters.q)}"><kbd>/</kbd></div><div class="grow"></div>
 <div class="selector">${icon("ListFilter", 17)}<select id="filter-status" aria-label="Статус">${options(Object.fromEntries(Object.entries(stages).map(([k, v]) => [k, v[1]])), S.filters.status, "Все статусы")}</select></div>
 <select id="filter-tariff" aria-label="Тариф">${options(tariffs, S.filters.tariff, "Все тарифы")}</select>
 ${button("export", "Экспорт", "Download", "", "secondary export")}</div><div id="register"></div></div>`;
  drawOrders();
}
function fold(s) {
  return String(s).toLowerCase().replaceAll("ё", "е").trim().replace(/\s+/g, " ");
}
function filtered() {
  const f = S.filters;
  return S.orders.filter(
    (o) =>
      (!f.status || o.status === f.status) &&
      (!f.tariff || o.tariff === f.tariff) &&
      (!f.q ||
        fold(
          [o.number, o.origin, o.destination, o.customer, o.cargo, o.tracking, o.plate, o.driver].join(" "),
        ).includes(fold(f.q))),
  );
}
const routeLine = (o) =>
  `<div class="line"><span>${esc(o.origin)}</span>${icon("ArrowRight", 15)}<span>${esc(o.destination)}</span></div>`;
function drawOrders() {
  const items = filtered(),
    box = $("#register");
  if (!items.length) {
    const has = Object.values(S.filters).some(Boolean);
    box.innerHTML = `<div class="empty">${icon("PackageSearch", 34)}<h3>${has ? "Заявок по фильтру нет" : "Пока нет перевозок"}</h3>
   ${has ? button("reset", "Сбросить фильтры") : button("new", "Создать заявку", "Plus")}</div>`;
    return;
  }
  box.innerHTML = `<div class="table-wrap"><table class="orders"><thead><tr>
 ${["Заявка", "Маршрут", "Груз", "Доставка", "Стоимость", "Статус", ""].map((h) => `<th>${h}</th>`).join("")}</tr></thead>
 <tbody>${items
   .map(
     (o) => `<tr tabindex="0" data-a="open" data-id="${o.id}" aria-label="Открыть ${o.number}">
 <td><b class="id">${o.number}</b><small>${esc(o.customer)}</small></td>
 <td>${routeLine(o)}<small>${fmt(o.distance)} км <span class="dot">·</span> ${o.tariff === "express" ? "<em>Экспресс</em>" : "Стандарт"}</small></td>
 <td>${esc(o.cargo)}<small>${fmt(o.weight)} кг <span class="dot">·</span> ${fmt(o.volume)} м³</small></td>
 <td>${date(o.arrival)}<small>${o.plate ? esc(o.plate) : "Без машины"}</small></td>
 <td class="price">${money(o.price)}</td><td>${badge(o.status)}</td><td>${icon("ChevronRight", 17)}</td></tr>`,
   )
   .join("")}</tbody>
 </table></div><div class="table-end"><span>Показано ${items.length} из ${S.orders.length}</span>${Object.values(S.filters).some(Boolean) ? button("reset", "Сбросить фильтры", null, "", "link") : ""}<div class="grow"></div><span>Сроки и тарифы учебные</span></div>`;
}
function fleetView() {
  $("#panel").innerHTML =
    `<div class="surface"><div class="tools"><h2>Машины и водители</h2><div class="grow"></div><span class="sub">Назначение доступно в карточке заявки</span></div>
 ${
   S.vehicles.length
     ? `<div class="table-wrap"><table><thead><tr><th>Машина</th><th>Водитель</th><th>Грузоподъёмность</th><th>Объём</th><th>Активных рейсов</th><th></th></tr></thead>
 <tbody>${S.vehicles
   .map(
     (
       t,
     ) => `<tr><td><b>${esc(t.model)}</b><small>${esc(t.plate)}</small></td><td>${esc(t.driver)}</td><td>${fmt(t.capacity)} кг</td><td>${fmt(t.space)} м³</td><td>${t.active}</td>
 <td>${!t.uses ? btn("truck", "Изменить", "Pencil", t.id) + btn("removeTruck", "Удалить", "Trash2", t.id, "ghost danger") : btn("trips", "Все рейсы машины", "ArrowRight", t.id)}</td></tr>`,
   )
   .join("")}</tbody></table></div>`
     : '<div class="empty">Добавьте первую машину и водителя.</div>'
 }</div>
 <p class="note">Водитель закреплён за автомобилем. Если машина есть в истории перевозок, её реквизиты сохраняются без изменений.</p>`;
}
function stats() {
  const delivered = S.orders.filter((o) => o.status === "delivered");
  const active = S.orders.filter((o) => ["road", "assigned"].includes(o.status));
  const unique = new Set(S.orders.flatMap((o) => [o.origin, o.destination]));
  const groups = [
    ["PackageCheck", "Доставлено", delivered.length],
    ["Weight", "Масса доставленных грузов", fmt(delivered.reduce((n, o) => n + o.weight, 0)) + " кг"],
    ["Route", "Городов в заявках", unique.size],
    ["Truck", "Активные рейсы", active.length],
  ];
  const group = (title, rows) =>
    `<div class="surface block"><h2>${title}</h2>${rows.map(([t, n]) => `<div class="bar"><span>${esc(t)}<b>${n}</b></span><progress max="${Math.max(S.orders.length, 1)}" value="${n}"></progress></div>`).join("")}</div>`;
  const routes = new Map();
  S.orders.forEach((o) => {
    const key = o.origin + " — " + o.destination;
    routes.set(key, (routes.get(key) || 0) + 1);
  });
  $("#metrics").innerHTML = groups
    .map(
      ([g, label, n]) =>
        `<div class="metric delivered"><span class="metric-icon">${icon(g, 21)}</span><div><span>${label}</span><b>${n}</b></div></div>`,
    )
    .join("");
  $("#panel").innerHTML = `<div class="two">${group(
    "Статусы заявок",
    Object.entries(stages).map(([k, v]) => [v[1], S.orders.filter((o) => o.status === k).length]),
  )}
 ${group("Частые направления", [...routes].sort((a, b) => b[1] - a[1]).slice(0, 5))}</div>
 <div class="surface block totals"><span>Стоимость доставленных перевозок</span><strong>${money(delivered.reduce((n, o) => n + o.price, 0))}</strong></div>
 <p class="note">Показатели рассчитаны по всем заявкам. Сумма включает только завершённые рейсы без учёта расходов перевозчика.</p>`;
}
// Калькулятор и форма используют один серверный расчёт.
function input(k, t, v = "", extra = "required maxlength=90", ph = "") {
  return `<label>${t}<input name="${k}" value="${esc(v)}" placeholder="${esc(ph)}" ${extra}></label>`;
}
const totalError = '<p class="error" role="alert"></p>';
const numberFields = ["weight", "volume", "manual_km", "capacity", "space", "vehicle_id"];
const formBody = (f) => {
  const body = Object.fromEntries(new FormData(f));
  for (const k of numberFields) if (k in body) body[k] = body[k] ? Number(body[k]) : null;
  return body;
};
function routeForm(o = {}) {
  return `<div class="two cities">${input("origin", "Откуда", o.origin || "Москва", "list=cities maxlength=80 required autocomplete=off")}
 ${input("destination", "Куда", o.destination || "Казань", "list=cities maxlength=80 required autocomplete=off")}</div>
 <div class="two">${input("weight", "Масса, кг", o.weight ?? 1000, "type=number min=1 max=100000 required")}
 ${input("volume", "Объём, м³", o.volume ?? 4, "type=number min=0.01 max=500 step=0.01 required")}</div>
 <div class="two">${input("departure", "Дата отправления", o.departure || S.today, "type=date min=2000-01-01 max=2099-12-31 required")}
 <label>Тариф<select name="tariff">${options(tariffs, o.tariff || "standard")}</select></label></div>
 <details ${o.manual_km ? "open" : ""}><summary>Указать расстояние вручную</summary>
 ${input("manual_km", "Расстояние, км", o.manual_km ?? "", "type=number min=1 max=30000", "Для городов вне списка")}
 <p class="sub">Пустое поле включает расчёт по учебной сети из ${S.cities.length} городов.</p></details>`;
}
function trip(o) {
  return `<div class="route-path">${o.route.map((x, i) => `${i ? icon("ChevronRight", 14) : ""}<span>${esc(x)}</span>`).join("")}</div>`;
}
function summary(o, compact = false) {
  return `<div class="cost ${compact ? "compact" : ""}"><small>Расчётная стоимость</small>
 <strong>${money(o.price)}</strong>
 ${trip(o)}<div class="breakdown"><span>Расстояние <b>${fmt(o.distance)} км</b></span>
 <span>Доставка <b>${date(o.arrival, true)}</b></span>
 ${compact ? "" : `<span>Расчётная масса <b>${fmt(o.billable)} кг</b></span><span>Дней в пути <b>${o.days}</b></span>`}</div></div>`;
}
function calculator() {
  $("#panel").innerHTML =
    `<div class="two calculator"><form id="calcForm" class="surface block stack">${totalError}<h2>Параметры рейса</h2>${routeForm(S.quote || {})}<button class="primary">Рассчитать стоимость</button></form>
 <div class="stack"><div id="calcResult" class="surface block"></div><div class="surface block tariff"><h3>Как считается цена</h3>
 <p>Учебная ставка за километр равна 12 ₽ плюс 0,018 ₽ за каждый килограмм расчётной массы. К стоимости пути прибавляется 900 ₽ за подачу машины.</p>
 <p>Из фактической и объёмной массы выбирается большая. Один кубометр равен 200 расчётным килограммам. Экспресс увеличивает цену на 25%.</p>
 <p>Плановый пробег за день составляет 600 км для стандартного тарифа и 800 км для экспресса. Расстояния и сроки ориентировочные.</p></div></div></div>`;
  preview($("#calcForm"));
}
async function preview(form) {
  const n = ++quoteRun,
    calc = form.id === "calcForm",
    box = form.querySelector(".live") || $("#calcResult");
  if (!box) return;
  const fields = formBody(form);
  if (!fields.origin || !fields.destination || !fields.weight || !fields.volume || !fields.departure) {
    box.innerHTML = '<p class="sub">Заполните маршрут и параметры груза.</p>';
    return;
  }
  try {
    const result = await api("quote", "POST", fields);
    if (n !== quoteRun || !form.isConnected) return;
    if (calc) S.quote = result;
    box.innerHTML =
      summary(result, !calc) +
      (calc
        ? button("useQuote", "Создать заявку", "ArrowRight", "", "primary full")
        : '<p class="sub">Учебные тарифы и расстояния</p>');
  } catch (e) {
    if (n === quoteRun) box.innerHTML = `<p class="error">${esc(e.message)}</p>`;
  }
}
function dialog(title, content, actions = "", cls = "") {
  modal.className = cls;
  modal.innerHTML = `<div class="modal-head"><h2 id="modalTitle">${esc(title)}</h2><div class="grow"></div>${actions}${btn("close", "Закрыть", "X", "", "ghost", 22)}</div>${totalError}${content}`;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function closeModal() {
  modal.close();
  S.current = null;
  clearTimeout(quoteTimer);
  quoteRun++;
  if (location.hash.startsWith("#order-")) history.replaceState(null, "", location.pathname);
}
function formEnd(label) {
  return `<div class="actions">${button("close", "Отмена", null)}<button class="primary" type="submit">${esc(label)}</button></div>`;
}
function orderForm(o = {}) {
  S.current = o.id ? o : null;
  dialog(
    o.id ? "Изменить " + o.number : "Новая заявка",
    `<form id="orderForm" class="stack pad" data-id="${o.id || ""}">
 <div class="two">${input("customer", "Заказчик", o.customer, "required maxlength=90 autofocus", "Название или ФИО")}
 ${input("phone", "Телефон", o.phone, "type=tel maxlength=25", "+7 (___) ___-__-__")}</div>
 ${input("cargo", "Наименование груза", o.cargo, "required maxlength=110", "Например, электроника")}${routeForm(o)}
 <div class="two">${input("pickup", "Адрес погрузки", o.pickup, "maxlength=140", "Улица, склад, ворота")}
 ${input("dropoff", "Адрес выгрузки", o.dropoff, "maxlength=140", "Улица, склад, ворота")}</div>
 <div class="live"></div>${formEnd(o.id ? "Сохранить" : "Создать заявку")}</form>`,
    "",
    "wide",
  );
  preview($("#orderForm"));
  $("#orderForm [name=customer]").focus();
}
function truckForm(t = {}) {
  dialog(
    t.id ? "Изменить машину" : "Добавить машину",
    `<form id="truckForm" data-id="${t.id || ""}" class="stack pad">
 <div class="two">${input("model", "Модель", t.model, "maxlength=55 required autofocus", "ГАЗель Next")}${input("plate", "Госномер", t.plate, "maxlength=18 required", "А 123 ВС 77")}</div>
 ${input("driver", "Имя водителя", t.driver, "maxlength=70 required", "Имя и фамилия")}
 <div class="two">${input("capacity", "Грузоподъёмность, кг", t.capacity, "type=number min=1 max=100000 required")}
 ${input("space", "Объём кузова, м³", t.space, "type=number min=0.01 max=500 step=0.01 required")}</div>
 ${formEnd(t.id ? "Сохранить" : "Добавить машину")}</form>`,
    "",
    "narrow",
  );
}
function choices(o) {
  const trucks = o.choices || [];
  let free = trucks.filter((t) => !t.reason);
  return `<section class="assign"><h3>Назначить машину</h3>
 ${
   free.length
     ? `<form id="assignForm"><select name="vehicle_id" required aria-label="Доступная машина">
 ${free.map((t) => `<option value="${t.id}">${esc(t.model)} · ${esc(t.plate)} · ${fmt(t.capacity)} кг · ${fmt(t.space)} м³</option>`).join("")}</select>
 <button class="primary" type="submit">Назначить</button></form>`
     : `<p class="sub">Подходящих машин нет. Добавьте машину в автопарк.</p>${button("addForOrder", "Добавить машину", "Plus")}`
 }
 ${
   trucks.length
     ? `<details class="availability"><summary>Подбор транспорта · доступно ${free.length} из ${trucks.length}</summary>
 ${trucks.map((t) => `<div class="checkrow"><span>${esc(t.model)} · ${esc(t.plate)}<small>${esc(t.driver)} · ${fmt(t.capacity)} кг · ${fmt(t.space)} м³</small></span><em class="${t.reason ? "blocked" : "free"}">${esc(t.reason || "Подходит")}</em></div>`).join("")}</details>`
     : ""
 }</section>`;
}
function statusActions(o) {
  let s = o.status;
  if (s === "new") return choices(o);
  let buttons =
    s === "assigned"
      ? button("status", "Снять назначение", null, "new") +
        button("status", "Выпустить в рейс", "Truck", "road", "primary")
      : s === "road"
        ? button("status", "Подтвердить доставку", "CheckCheck", "delivered", "primary")
        : "";
  return `<section class="assign">${o.model ? `<h3>${esc(o.model)} · ${esc(o.plate)}</h3><span class="sub">Водитель ${esc(o.driver)}</span>` : ""}${buttons ? `<div class="actions">${buttons}</div>` : ""}</section>`;
}
const info = (t, v) => `<div><small>${esc(t)}</small><b>${esc(v || "Не указано")}</b></div>`;
async function openOrder(id) {
  const o = await api("orders/" + id);
  S.current = o;
  history.replaceState(null, "", "#order-" + id);
  let edit = o.status === "new" ? btn("edit", "Редактировать", "Pencil") : "";
  let cancel = ["new", "assigned"].includes(o.status)
    ? button("status", "Отменить заявку", null, "cancelled", "link danger")
    : "";
  let erase = ["new", "cancelled"].includes(o.status)
    ? button("delete", "Удалить", "Trash2", "", "link danger")
    : "";
  const actions = edit + btn("print", "Распечатать маршрутный лист", "Printer");
  dialog(
    "Заявка " + o.number,
    `<div class="pad detail">
 <div class="detail-title">${routeLine(o)}${badge(o.status)}</div>
 <div class="trip">${trip(o)}<div class="two">${info("Отправление", date(o.departure, true))}${info("Плановая доставка", date(o.arrival, true))}</div></div>
 <div class="facts two">
 ${info("Заказчик", o.customer)}${info("Телефон", o.phone)}
 ${info("Груз", o.cargo)}${info("Масса и объём", fmt(o.weight) + " кг · " + fmt(o.volume) + " м³")}
 ${info("Погрузка", o.pickup)}${info("Выгрузка", o.dropoff)}
 ${info("Тариф и расстояние", tariffs[o.tariff] + " · " + fmt(o.distance) + " км")}${info("Стоимость", money(o.price))}
 </div>
 ${statusActions(o)}
 <div class="tracking"><span>Код отслеживания</span><b>${o.tracking}</b>${btn("copy", "Скопировать локальную ссылку", "Copy")}</div>
 <div class="timeline"><h3>История заявки</h3><form id="commentForm"><input name="body" placeholder="Комментарий диспетчера" aria-label="Комментарий" required maxlength="1000"><button class="secondary" type="submit" aria-label="Отправить">${icon("Send", 17)}</button></form>
 ${o.events.map((e) => `<div class="event"><i></i><div>${esc(e.body)}<small>${esc(e.name)} · ${moment(e.created)} МСК</small></div></div>`).join("")}</div>
 <div class="bottom">${cancel}<div class="grow"></div>${erase}</div>
 <p class="print-note">Внутренний маршрутный лист. Учебный пример. Стоимость и даты ориентировочные.</p></div>`,
    actions,
    "drawer",
  );
}
function trackingCard(o) {
  return `<div class="stack track-result">${badge(o.status)}${trip(o)}
 ${info("Отправление", date(o.departure, true))}${info("Плановая доставка", date(o.arrival, true))}
 <small>Последнее изменение статуса или данных · ${moment(o.updated)} МСК</small></div>`;
}
function track() {
  dialog(
    "Отследить груз",
    `<form class="stack pad" id="trackForm">
 ${input("code", "Код отслеживания", "", "required autofocus maxlength=16 minlength=16", "16 символов из заявки")}
 <button class="primary">Найти груз</button><div id="trackBox"></div></form>`,
    "",
    "narrow",
  );
}
function help() {
  dialog(
    "Как работать в «Транзите»",
    `<section class="stack pad help">
 <h3>Создание заявки</h3><p>Нажмите «Новая заявка» или клавишу N. Города можно выбрать из подсказок. Для другого направления укажите расстояние вручную.</p>
 <h3>Назначение машины</h3><p>Откройте заявку и разверните «Подбор транспорта». Сервис проверяет массу, объём, даты и занятость водителя. В один день машина может обслуживать только один активный рейс.</p>
 <h3>Обновление данных</h3><p>При отправке и доставке меняйте статус вручную. Нажмите значок обновления в верхней панели, чтобы увидеть изменения другого диспетчера.</p>
 <h3>Отчёты</h3><p>Клавиша / переводит в поиск. «Экспорт» сохраняет CSV с учётом фильтров. В карточке можно распечатать маршрутный лист и скопировать ссылку для отслеживания на этом компьютере.</p>
 <p class="sub">Учебное приложение. Сафиуллин Тимур. Данные и тарифы демонстрационные.</p></section>`,
    "",
    "narrow",
  );
}
async function navigate(page) {
  S.page = page;
  S.filters = {};
  await load();
  window.scrollTo(0, 0);
}
async function setStatus(status, vehicle_id) {
  const o = S.current;
  if (status === "cancelled" && !confirm(`Отменить заявку ${o.number}?`)) return;
  await api(`orders/${o.id}/status`, "PATCH", { status, vehicle_id, version: o.version });
  await load();
  await openOrder(o.id);
}
async function action(el) {
  const a = el.dataset.a,
    key = el.dataset.id,
    id = +key,
    o = S.current;
  const truck = S.vehicles.find((t) => t.id === id);
  switch (a) {
    case "nav":
      return navigate(key);
    case "help":
      return help();
    case "refresh":
      await load();
      showMessage("Данные обновлены");
      break;
    case "track":
      return track();
    case "open":
      return openOrder(id);
    case "close":
      return closeModal();
    case "new":
      return orderForm();
    case "useQuote":
      return orderForm(S.quote);
    case "edit":
      return orderForm(o);
    case "status":
      return setStatus(key);
    case "filter-status":
      S.filters.status = S.filters.status === key ? "" : key;
      ordersView();
      break;
    case "reset":
      S.filters = {};
      ordersView();
      break;
    case "export":
      location.href = "/api/export.csv?" + new URLSearchParams(S.filters);
      break;
    case "print":
      window.print();
      break;
    case "copy": {
      const url = location.origin + "/#track/" + o.tracking;
      try {
        await navigator.clipboard.writeText(url);
        el.innerHTML = icon("Check");
        setTimeout(() => (el.innerHTML = icon("Copy")), 1400);
      } catch {
        prompt("Скопируйте локальную ссылку", url);
      }
      break;
    }
    case "truck":
      S.current = null;
      return truckForm(truck);
    case "addForOrder":
      return truckForm();
    case "trips":
      S.page = "orders";
      S.filters = { q: truck.plate };
      render();
      break;
    case "removeTruck":
      if (confirm(`Удалить машину ${truck.plate}?`)) {
        await api("vehicles/" + id, "DELETE", { version: truck.version });
        await load();
        showMessage("Машина удалена");
      }
      break;
    case "delete":
      if (confirm(`Удалить ${o.number} вместе с историей?`)) {
        await api("orders/" + o.id, "DELETE", { version: o.version });
        closeModal();
        await load();
        showMessage("Заявка удалена");
      }
      break;
    case "login":
    case "register":
      auth(a === "register");
      break;
    case "demo":
      await api("demo", "POST", {});
      delete localStorage.trLoggedOut;
      await start();
      break;
    case "logout":
      await api("logout", "POST", {});
      localStorage.trLoggedOut = "1";
      location.replace("/");
      break;
  }
}
async function submit(form) {
  const data = formBody(form),
    id = Number(form.dataset.id),
    o = S.current;
  switch (form.id) {
    case "login":
      await api(form.dataset.mode, "POST", data);
      delete localStorage.trLoggedOut;
      return start();
    case "calcForm":
      return preview(form);
    case "orderForm": {
      if (id) data.version = o.version;
      const saved = await api(id ? "orders/" + id : "orders", id ? "PATCH" : "POST", data);
      closeModal();
      S.quote = null;
      await navigate("orders");
      return openOrder(saved.id);
    }
    case "truckForm": {
      if (id) data.version = S.vehicles.find((v) => v.id === id).version;
      await api(id ? "vehicles/" + id : "vehicles", id ? "PATCH" : "POST", data);
      closeModal();
      await load();
      if (o) return openOrder(o.id);
      showMessage(id ? "Изменения сохранены" : "Машина добавлена");
      break;
    }
    case "assignForm":
      return setStatus("assigned", data.vehicle_id);
    case "commentForm":
      await api(`orders/${o.id}/comments`, "POST", data);
      await openOrder(o.id);
      $("#commentForm input").focus();
      break;
    case "trackForm":
      $("#trackBox").innerHTML = "";
      $("#trackBox").innerHTML = trackingCard(await api("track/" + encodeURIComponent(data.code.trim())));
      break;
  }
}
document.addEventListener("click", (event) => {
  const el = event.target.closest("[data-a]");
  if (!el || el.disabled) return;
  const btn = el.tagName === "BUTTON";
  if (btn) el.disabled = true;
  action(el)
    .catch(report)
    .finally(() => {
      if (btn) el.disabled = false;
    });
});
document.addEventListener("submit", (event) => {
  event.preventDefault();
  const b = event.submitter;
  if (b) b.disabled = true;
  if (modal.open) $("#modal .error").textContent = "";
  submit(event.target)
    .catch(report)
    .finally(() => {
      if (b) b.disabled = false;
    });
});
modal.addEventListener("cancel", (e) => {
  e.preventDefault();
  closeModal();
});
modal.addEventListener("click", (e) => {
  if (e.target !== modal) return;
  const r = modal.getBoundingClientRect();
  if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeModal();
});
document.addEventListener("input", (e) => {
  const el = e.target;
  if (el.id === "search") {
    S.filters.q = el.value;
    drawOrders();
    return;
  }
  if (["orderForm", "calcForm"].includes(el.form?.id)) {
    clearTimeout(quoteTimer);
    quoteRun++;
    if ($("#calcResult") && el.form.id === "calcForm")
      $("#calcResult").innerHTML = '<p class="sub">Пересчёт…</p>';
    quoteTimer = setTimeout(() => preview(el.form), 160);
  }
});
document.addEventListener("change", (e) => {
  if (e.target.id.startsWith("filter-")) {
    const key = e.target.id.slice(7);
    S.filters[key] = e.target.value;
    metrics();
    drawOrders();
  }
});
document.addEventListener("keydown", (e) => {
  if (
    modal.open ||
    !S.user ||
    e.ctrlKey ||
    e.altKey ||
    e.metaKey ||
    e.target.matches("input,textarea,select")
  )
    return;
  if (e.key === "/" && $("#search")) {
    e.preventDefault();
    $("#search").focus();
  }
  if (e.code === "KeyN") {
    e.preventDefault();
    orderForm();
  }
  if (e.key === "Enter" && e.target.matches("tr[data-a]")) e.target.click();
});
setInterval(() => {
  if (S.user && !document.hidden) api("health").catch(() => online(false));
}, 25000);
start().catch((e) => {
  if ($("#auth").hidden === false && !$("#auth .error")) auth();
  report(e);
});
