# Настройка и эксплуатация

Команды выполняются из корня репозитория. Для запуска сервиса нужны Docker и Docker Compose. Для команд на хосте используется Python 3.14 и pip с поддержкой групп зависимостей.

## Переменные окружения

Если `.env` ещё нет, скопируйте `.env.example`. Заполните `POSTGRES_PASSWORD` и `JWT_SECRET_KEY`. Для JWT нужен секрет длиной не менее 32 байт. Случайный ключ можно сгенерировать командой:

```bash
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Переменные окружения имеют приоритет над `.env`. В таблице приведены значения по умолчанию для приложения и локального Compose.

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `APP_NAME` | `Meeting Room Booking API` | Название приложения в OpenAPI |
| `APP_VERSION` | `1.0.0` | Версия приложения |
| `DEBUG` | `false` | Режим отладки и подробное логирование приложения |
| `POSTGRES_HOST` | `127.0.0.1` | Адрес БД при работе с хоста. В контейнере API используется `postgres` |
| `POSTGRES_PORT` | `5432` | Порт БД на хосте. В контейнерной сети используется `5432` |
| `POSTGRES_DB` | `negotiation_rooms` | Имя базы |
| `POSTGRES_USER` | `negotiation_rooms` | Пользователь PostgreSQL |
| `POSTGRES_PASSWORD` | — | Пароль PostgreSQL, обязателен для Compose |
| `JWT_SECRET_KEY` | — | Секрет подписи JWT, обязателен для выдачи токена |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Срок жизни токена в минутах |
| `CALENDAR_BASE_URL` | `http://127.0.0.1:9000` | Адрес календаря. Compose направляет API на `http://calendar:9000` |
| `CALENDAR_CONNECT_TIMEOUT` | `1` | Таймаут соединения в секундах |
| `CALENDAR_READ_TIMEOUT` | `2` | Таймаут чтения в секундах |
| `CALENDAR_MAX_ATTEMPTS` | `3` | Максимальное число попыток запроса |
| `CALENDAR_RETRY_BASE_DELAY` | `0.1` | Начальная задержка перед повтором в секундах |
| `CALENDAR_RETRY_JITTER` | `0.1` | Максимальная случайная добавка к задержке в секундах |
| `BOOKING_EXPIRATION_CHECK_INTERVAL` | `10` | Интервал фоновой проверки просроченных броней в секундах |
| `API_PORT` | `8000` | Порт API на хосте, настраивается через Compose |
| `CALENDAR_PORT` | `9000` | Порт заглушки на хосте, настраивается через Compose |

## Работа со стендом

Команды запуска и первичной настройки — в [README](../README.md). Compose ждёт готовности PostgreSQL по healthcheck. Для API и заглушки Compose проверяет, что контейнеры запущены. Ответ по HTTP можно проверить отдельно:

```bash
curl -f http://127.0.0.1:8000/api/v1/health
curl -f http://127.0.0.1:9000/20300101
```

API и заглушка собираются из отдельных Dockerfile и работают без root. PostgreSQL хранит данные в томе `postgres_data`. Команды `docker compose stop` и `docker compose down` сохраняют том.

```bash
docker compose ps
docker compose logs -f api calendar
```

Для стенда используется заглушка, которая считает будни рабочими днями. Вне этого Compose адрес реального производственного календаря можно задать через `CALENDAR_BASE_URL`. Сервис кэширует успешные ответы по датам на время жизни процесса. При недоступности календаря применяется правило «понедельник — пятница», а созданная бронь получает `calendar_data_stale=true`.

## Миграции и учебные аккаунты

В контейнере API применить миграции и проверить текущую ревизию можно так:

```bash
docker compose exec api python -m alembic upgrade head
docker compose exec api python -m alembic current
```

Миграции `0001`–`0005` создают пользователей, переговорные, брони с ограничением пересечений, хранилище идемпотентности и каталог оборудования со связями. В локальном окружении те же команды Alembic можно запускать без префикса `docker compose exec api`, используя настройки подключения к БД с хоста.

```bash
docker compose exec api python -m app.commands.seed_users
```

| Логин | Учебный пароль | Роль |
| --- | --- | --- |
| `alice` | `alice-secret` | `employee` |
| `bob` | `bob-secret` | `employee` |
| `admin` | `admin-secret` | `admin` |

Повторная команда сохраняет существующие пароли и роли. Учебные аккаунты предназначены для локального стенда и тестов.
