# Negotiation Rooms

Backend-сервис бронирования переговорных комнат. На текущем этапе основной API реализует только проверку живости (`GET /api/v1/health`). Заглушка производственного календаря запускается отдельно.

## Подготовка окружения

Команды рассчитаны на Linux (Bash/Zsh). Выполняйте их из корня репозитория.

Создайте и активируйте виртуальное окружение:

```bash
python -m venv .venv
source .venv/bin/activate
```

Для установки групп зависимостей из `pyproject.toml` нужен pip версии 25.1 или новее:

```bash
python -m pip install --upgrade pip
```

Для выхода из виртуального окружения:

```bash
deactivate
```

## Development

Установите зависимости разработки, включая production-зависимости:

```bash
python -m pip install --group dev
```

Запустите основной API с автоматической перезагрузкой при изменении кода:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Для запуска заглушки календаря используйте отдельный терминал с активированным виртуальным окружением:

```bash
python -m uvicorn stub_calendar.main:app --host 127.0.0.1 --port 9000 --reload
```

## Production

В отдельном чистом виртуальном окружении установите только production-зависимости:

```bash
python -m pip install --group prod
```

Запуск основного API без автоматической перезагрузки:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Для локальной проверки можно отдельно запустить заглушку без автоматической перезагрузки:

```bash
python -m uvicorn stub_calendar.main:app --host 127.0.0.1 --port 9000
```

Это запуск без режима автоматической перезагрузки. Полноценное production-развёртывание будет описано после настройки Docker и базы данных.

## Проверка основного API

```bash
curl -i http://127.0.0.1:8000/api/v1/health
```

Ожидаемый ответ: `200 OK`, тело `{"status":"ok"}`. Авторизация не нужна.

Документация Swagger UI: <http://127.0.0.1:8000/docs>.

## Проверка заглушки

```bash
curl http://127.0.0.1:9000/20261221
```

Ожидаемый ответ — `0` (рабочий день).

## Приёмочные тесты

После реализации и запуска основного API на порту 8000 и заглушки на порту 9000 выполните в отдельном терминале с активированным dev-окружением:

```bash
BASE_URL=http://localhost:8000/api/v1 \
CALENDAR_STUB_URL=http://localhost:9000 \
python -m pytest tests/acceptance -v
```

До реализации остальных операций API полный набор приёмочных тестов не может успешно завершиться.

Проверка сбора всех тестов без запуска серверов:

```bash
python -m pytest tests/acceptance --collect-only -q
```

На текущем этапе можно запустить только реализованный healthcheck (основной API должен быть запущен на порту 8000):

```bash
python -m pytest tests/acceptance/test_contract.py::test_health_is_public -v
```
