# Negotiation Rooms

Backend-сервис бронирования переговорных комнат. На текущем этапе основной API реализует проверку живости (`GET /api/v1/health`), получение токена (`POST /api/v1/auth/token`), создание и чтение переговорных (`/api/v1/resources`). Заглушка производственного календаря запускается отдельно.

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

## Конфигурация

Из корня проекта создайте локальный файл настроек:

```bash
cp .env.example .env
```

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `APP_NAME` | `Meeting Room Booking API` | Название приложения в OpenAPI |
| `APP_VERSION` | `1.0.0` | Версия приложения в OpenAPI |
| `DEBUG` | `false` | Отладочный режим FastAPI и уровень логирования приложения |
| `POSTGRES_HOST` | `127.0.0.1` | Адрес PostgreSQL |
| `POSTGRES_PORT` | `5432` | Порт PostgreSQL |
| `POSTGRES_DB` | `negotiation_rooms` | Имя базы данных |
| `POSTGRES_USER` | `negotiation_rooms` | Пользователь PostgreSQL |
| `POSTGRES_PASSWORD` | Пустое значение | Пароль PostgreSQL, задайте в `.env` |
| `JWT_SECRET_KEY` | Пустое значение | Секретный ключ подписи JWT, задайте в `.env` |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Срок жизни токена в минутах |
| `CALENDAR_BASE_URL` | `http://127.0.0.1:9000` | Базовый адрес производственного календаря |
| `CALENDAR_CONNECT_TIMEOUT` | `1` | Таймаут соединения в секундах |
| `CALENDAR_READ_TIMEOUT` | `2` | Таймаут чтения ответа в секундах |
| `CALENDAR_MAX_ATTEMPTS` | `3` | Максимальное число попыток запроса |
| `CALENDAR_RETRY_BASE_DELAY` | `0.1` | Начальная пауза перед повторной попыткой в секундах |
| `CALENDAR_RETRY_JITTER` | `0.1` | Максимальная случайная добавка к паузе в секундах |

Файл `.env` не коммитится. Переменные окружения имеют приоритет над `.env`.
Без `.env` используются значения по умолчанию. При изменении настроек
перезапустите приложение. В production оставляйте `DEBUG=false`.

Для подписи JWT сгенерируйте случайный секретный ключ:

```bash
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Запишите полученное значение в `JWT_SECRET_KEY` в локальном файле `.env`.
Для выдачи токена требуется ключ длиной не менее 32 байт.

При `DEBUG=true` запрос `GET /api/v1/health` выводит в лог приложения
сообщение `Health check requested` уровня DEBUG. При `DEBUG=false` этого
сообщения нет. Стандартные access-логи Uvicorn продолжают выводиться в обоих
режимах. HTTP-ответ healthcheck не меняется.
Логирование настраивается централизованно в `app/core/logger.py`.
В модулях используйте `from app.core.logger import logger` и вызовы
`logger.debug(...)`, `logger.info(...)` и других уровней без проверки `DEBUG`.

Для разового запуска в debug-режиме можно переопределить настройку:

```bash
DEBUG=true python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## PostgreSQL

Перед запуском установите собственный пароль `POSTGRES_PASSWORD` в локальном
файле `.env`. Запустите PostgreSQL через Docker Compose:

```bash
docker compose up -d --wait postgres
```

Для проверки подключения выполните из корня проекта в активированном
виртуальном окружении с установленными зависимостями:

```bash
python - <<'PY'
import asyncio

from sqlalchemy import text

from app.infrastructure.database import engine, session_factory

async def main():
    try:
        async with session_factory() as session:
            print(await session.scalar(text("SELECT 1")))
    finally:
        await engine.dispose()

asyncio.run(main())
PY
```

Ожидаемый результат — `1`. Данные PostgreSQL сохраняются в Docker-томе.
Чтобы остановить базу, выполните `docker compose stop postgres`.

SQLAlchemy настраивается в `app/infrastructure/database.py`. Фабрика сессий создаёт
отдельную асинхронную сессию для каждого сценария работы с базой.
Пул соединений закрывается при остановке приложения.

## Миграции базы данных

После запуска PostgreSQL и установки зависимостей примените миграции Alembic:

```bash
python -m alembic upgrade head
```

Alembic использует те же настройки подключения из `.env`, что и приложение.
Первая миграция создаёт таблицу `users` с уникальным логином, хешем пароля
и ролью пользователя (`employee` или `admin`).
Вторая миграция создаёт таблицу `resources` для переговорных с названием,
вместимостью, признаком активности и временем создания.
Третья миграция создаёт таблицу `bookings` и устанавливает расширение `btree_gist`
для запрета пересечения активных броней одной переговорной на уровне PostgreSQL.
Четвёртая миграция создаёт таблицу `booking_idempotency` для хранения ключей,
отпечатков запросов и первоначальных результатов создания бронирований.

Чтобы проверить текущую версию схемы:

```bash
python -m alembic current
```

При изменении ORM-моделей создавайте миграции командой:

```bash
python -m alembic revision --autogenerate -m "describe changes"
```

Проверьте сгенерированный файл и затем примените его командой
`python -m alembic upgrade head`.

## Первоначальные пользователи

После применения миграций создайте пользователей для локальной разработки
и приёмочных тестов:

```bash
python -m app.commands.seed_users
```

Команда добавляет пользователей `alice` и `bob` с ролью `employee`,
а также `admin` с ролью `admin`. Пароли заданы в ТЗ для тестовых аккаунтов.
В базе сохраняются их хеши Argon2id. Повторный запуск команды пропускает
существующие логины, сохраняя их текущие пароли и роли.

## Авторизация

После настройки JWT, запуска PostgreSQL, применения миграций, создания
пользователей и запуска API запросите токен:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"alice-secret"}'
```

При успешной аутентификации API возвращает `200 OK`, поля
`access_token` и `token_type: "bearer"`. JWT подписан с помощью HS256
и по умолчанию действует 30 минут. При неверных учётных данных возвращается
`401`, при ошибках валидации запроса — `422`.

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

Клиент календаря использует заданный `CALENDAR_BASE_URL`. По умолчанию это
локальная заглушка, для production укажите `https://isdayoff.ru`.
Успешные ответы кешируются по датам на время работы приложения. При недоступности
календаря применяется правило «понедельник — пятница», результат помечается
как приблизительный и может быть повторно запрошен при следующем обращении.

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

На текущем этапе можно проверить healthcheck и запрет создания переговорных для сотрудников (основной API должен быть запущен на порту 8000):

```bash
python -m pytest tests/acceptance/test_contract.py::test_health_is_public \
  tests/acceptance/test_contract.py::test_only_admin_creates_resources -v
```

## Модульные тесты

Установите dev-зависимости и выполните (серверы запускать не нужно):

```bash
python -m pytest tests/unit -v
```

## Интеграционные тесты

После запуска PostgreSQL и применения миграций выполните:

```bash
python -m pytest tests/integration -v
```

Тесты проверяют ограничения таблицы `bookings`, работу репозитория бронирований,
идемпотентность и конкурентные операции на реальном PostgreSQL. Созданные для
проверок записи удаляются после завершения.
