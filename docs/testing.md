# Запуск тестов

Команды выполняются из корня репозитория в Bash. Для тестов на хосте подготовьте локальное окружение:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --group dev
```

## Модульные тесты

```bash
python -m pytest tests/unit -q
```

Серверы для модульных тестов запускать не требуется.

## Интеграционные тесты

Укажите параметры PostgreSQL в `.env` по [инструкции настройки](setup.md). Запустите БД и примените миграции из активированного окружения:

```bash
docker compose up -d --wait postgres
python -m alembic upgrade head
python -m pytest tests/integration -q
```

Интеграционные тесты проверяют ограничения PostgreSQL, транзакции, конкурентные запросы и HTTP-роуты. Используйте отдельную тестовую БД. API и заглушку отдельно запускать не требуется.

## Полный приёмочный прогон

Приёмочные тесты обращаются к контейнерам по HTTP. Сценарии используют одни и те же учебные аккаунты, а созданные брони остаются между тестами. Поэтому для полного прогона очищаем брони и ключи идемпотентности перед каждым сценарием **только во временной БД**. Два сценария отказа календаря запускаем первыми, пока кэш API пуст.

Выполните весь блок в Bash из корня репозитория. Он создаёт отдельный Compose-проект с новым томом и удаляет его по завершении. Порты `18080`, `19000` и `15432` должны быть свободны.

```bash
(
  set -euo pipefail

  export COMPOSE_PROJECT_NAME="booking-acceptance-$(python -c 'from uuid import uuid4; print(uuid4().hex[:12])')"
  export API_PORT=18080 CALENDAR_PORT=19000 POSTGRES_PORT=15432
  export POSTGRES_DB=booking_acceptance POSTGRES_USER=booking_acceptance
  export POSTGRES_PASSWORD="$(python -c 'import secrets; print(secrets.token_urlsafe(24))')"
  export JWT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
  export DEBUG=false
  export BASE_URL="http://127.0.0.1:$API_PORT/api/v1"
  export CALENDAR_STUB_URL="http://127.0.0.1:$CALENDAR_PORT"

  trap 'docker compose down --volumes --rmi local' EXIT
  docker compose up -d --build --wait
  docker compose exec -T api python -m alembic upgrade head
  docker compose exec -T api python -m app.commands.seed_users
  curl -fsS --retry 20 --retry-connrefused --retry-delay 1 "$BASE_URL/health" >/dev/null
  curl -fsS --retry 20 --retry-connrefused --retry-delay 1 "$CALENDAR_STUB_URL/control/mode" >/dev/null

  run_case() {
    docker compose exec -T postgres sh -ec '
      psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
        -c "TRUNCATE TABLE booking_idempotency, bookings"
    '
    python -m pytest -q "$1"
  }

  outage=tests/acceptance/test_hard.py::test_service_survives_calendar_outage
  slow=tests/acceptance/test_hard.py::test_slow_calendar_does_not_hang_the_request
  collection=$(python -m pytest tests/acceptance --collect-only -q)
  mapfile -t nodes < <(printf '%s\n' "$collection" | grep '^tests/acceptance/.*::')
  test "${#nodes[@]}" -gt 0

  run_case "$outage"
  run_case "$slow"
  for node in "${nodes[@]}"; do
    case "$node" in
      "$outage"|"$slow") continue ;;
    esac
    run_case "$node"
  done
  printf 'Успешно пройдено сценариев: %s\n' "${#nodes[@]}"
)
```

При любой ошибке блок останавливает прогон и очищает временный стенд. Для запуска одного сценария на уже подготовленном стенде достаточно задать `BASE_URL` и `CALENDAR_STUB_URL` и передать его узел в `pytest`.
