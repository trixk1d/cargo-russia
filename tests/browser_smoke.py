"""Дополнительная проверка в Chromium. См. инструкцию в README."""

import os
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from transit.server import create_server


def scenario(w, base, browser):
    page = browser.new_page(viewport={"width": 1440, "height": 940}, timezone_id="Europe/Moscow")
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(base, wait_until="networkidle")

    def find(s):
        return page.locator(s)

    def click(a):
        find('[data-a="' + a + '"]').first.click()

    def fill(name, value):
        find('[name="' + name + '"]').fill(str(value))

    def nav(name):
        find('nav [data-id="' + name + '"]').click()

    def save():
        find("#modal button[type=submit]").first.click()

    def close():
        page.keyboard.press("Escape")
        expect(find("dialog")).not_to_be_visible()

    expect(find(".orders tbody tr")).to_have_count(12)
    nav("quote")
    expect(find(".cost strong")).to_have_text("25 200 ₽")
    find('[name="tariff"]').select_option("express")
    expect(find(".cost strong")).to_have_text("31 500 ₽")
    click("useQuote")
    fill("customer", "Тест браузера")
    fill("cargo", "Учебный груз")
    save()
    expect(find("#modalTitle")).to_have_text("Заявка ТР-0013")
    click("edit")
    fill("weight", 1200)
    save()
    expect(find(".facts")).to_contain_text("1 200 кг")
    find(".availability summary").click()
    expect(find(".checkrow")).to_have_count(8)
    find("#assignForm button").click()
    expect(find(".detail-title .badge")).to_have_text("Назначена")
    find('[data-id="road"][data-a="status"]').click()
    expect(find(".detail-title .badge")).to_have_text("В пути")
    fill("body", "Контроль погрузки")
    find("#commentForm button").click()
    expect(find(".timeline")).to_contain_text("Контроль погрузки")
    code = find(".tracking b").text_content()
    other = browser.new_page()
    other.goto(base + "#track/" + code)
    expect(other.locator("#trackBox")).to_contain_text("В пути")
    expect(other.locator("body")).not_to_contain_text("Тест браузера")
    other.close()
    find('[data-id="delivered"][data-a="status"]').click()
    expect(find(".detail-title .badge")).to_have_text("Доставлена")
    page.pdf(path=w / "route.pdf", format="A4")
    assert (w / "route.pdf").stat().st_size > 10000
    close()
    page.reload(wait_until="networkidle")
    find("#search").fill("Тест браузера")
    find("#filter-status").select_option("delivered")
    expect(find(".orders tbody tr")).to_have_count(1)
    with page.expect_download() as downloaded:
        click("export")
    report = downloaded.value.path().read_text(encoding="utf-8-sig")
    assert "Тест браузера" in report and "ТР-0012" not in report
    nav("fleet")
    click("truck")
    for k, v in dict(
        model="Лабораторная", plate="А220АН16", driver="Тестовый Водитель", capacity=1500, space=14
    ).items():
        fill(k, v)
    save()
    row = find("tbody tr").filter(has_text="Лабораторная")
    expect(row).to_have_count(1)
    row.locator('[data-a="truck"]').click()
    fill("capacity", 1700)
    save()
    expect(row).to_contain_text("1 700 кг")
    row.locator('[data-a="removeTruck"]').click()
    expect(row).to_have_count(0)
    nav("stats")
    expect(find(".totals")).to_contain_text("₽")
    nav("orders")
    click("new")
    fill("customer", "Новая заявка")
    fill("cargo", "Тест")
    save()
    find('[data-a="status"][data-id="cancelled"]').click()
    expect(find(".detail-title .badge")).to_have_text("Отменена")
    click("delete")
    expect(find(".orders tbody tr")).to_have_count(13)
    click("logout")
    click("register")
    fill("name", "Тестировщик")
    fill("email", "browser@example.test")
    fill("password", "local-test")
    find(".login .primary").click()
    expect(find(".profile b")).to_have_text("Тестировщик")
    click("logout")
    fill("email", "browser@example.test")
    fill("password", "local-test")
    find(".login .primary").click()
    expect(find(".profile b")).to_have_text("Тестировщик")
    page.set_viewport_size({"width": 390, "height": 844})
    find(".orders tbody tr").first.click()
    find(".detail").wait_for()
    assert page.evaluate("document.body.scrollWidth") == 390
    assert not errors, errors
    print("UI: OK")
    browser.close()


def main():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        w = Path(folder)
        with create_server(w / "browser.sqlite3", port=0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser = pw.chromium.launch(executable_path=os.getenv("TRANSIT_CHROMIUM"))
                scenario(w, f"http://127.0.0.1:{server.server_port}/", browser)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
