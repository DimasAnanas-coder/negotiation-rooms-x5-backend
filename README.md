# Negotiation Rooms

API бронирования переговорных на FastAPI и PostgreSQL. Сотрудники смотрят свободные интервалы, создают, подтверждают и отменяют свои брони. Администратор управляет переговорными и каталогом оборудования. Переговорные можно фильтровать по оснащению.

## Быстрый запуск

Из корня репозитория подготовьте `.env` по примеру `.env.example`. Укажите свой `POSTGRES_PASSWORD` и случайный `JWT_SECRET_KEY` длиной не менее 32 байт. Затем запустите API, PostgreSQL и заглушку календаря:

```bash
docker compose up -d --build --wait
docker compose exec api python -m alembic upgrade head
docker compose exec api python -m app.commands.seed_users
```

[Swagger UI](http://127.0.0.1:8000/docs) · [Проверка API](http://127.0.0.1:8000/api/v1/health)

Остановить стенд с сохранением данных можно командой `docker compose down`.

## Где читать дальше

- [Настройка и эксплуатация](docs/setup.md) — переменные окружения, Compose, миграции и учебные аккаунты.
- [Работа с API](docs/api.md) — авторизация, брони, свободные интервалы и оборудование.
- [Запуск тестов](docs/testing.md) — модульные, интеграционные и приёмочные проверки.
- [Контракт OpenAPI](openapi.yaml) · [Журнал решений](DECISIONS.md)
