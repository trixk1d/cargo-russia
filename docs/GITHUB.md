# Работа с репозиторием «Транзит»

[Открытый репозиторий trixk1d/cargo-russia](https://github.com/trixk1d/cargo-russia) принадлежит аккаунту trixk1d. Основная ветка — `main`. Автор проекта — Сафиуллин Тимур.

## Получить копию для проверки

Выберите папку, где ещё нет каталога cargo-russia. Откройте терминал и выполните

```bash
git clone --branch main https://github.com/trixk1d/cargo-russia.git
cd cargo-russia
git branch --show-current
python app.py
```

На экране появится имя ветки `main`, затем адрес приложения. Откройте [локальную страницу](http://127.0.0.1:8000). Если команда `python` в Windows недоступна, попробуйте `py -3 app.py`.

В VS Code откройте папку через меню «Файл», в PyCharm через «Open». Нужен корень со скриптом app.py. История коммитов доступна через `git log --oneline -6`. Для защиты пригодятся [сценарий](DEFENSE.md), [презентация](Transit.pptx) и [PDF с командами](Transit-Defense.pdf).

## Обновить исходный код

Если в клоне нет незавершённых правок, получить новые изменения можно командой `git pull --ff-only origin main`. Файлы SQLite лежат в локальном каталоге data и не входят в репозиторий.

Чтобы опубликовать свои правки, проверьте `git status` и `git diff`. Пример для изменения README

```bash
python -m unittest discover -v
git add README.md
git diff --cached
git commit -m "Уточнить инструкцию по запуску"
git push origin main
```

Для записи необходим доступ к аккаунту с правами на этот репозиторий. Если Git предложит войти, используйте авторизацию через браузер. Не добавляйте в коммиты личные данные заказчиков, пароли и локальную базу. Для работы через Git используйте клон. Архив ZIP предназначен для запуска без истории Git.

[Скачать Git](https://git-scm.com/downloads/) · [Скачать Python](https://www.python.org/downloads/)
