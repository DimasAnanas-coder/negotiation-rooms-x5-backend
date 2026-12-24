FROM python:3.14.10-slim-bookworm AS dependencies

WORKDIR /build
COPY pyproject.toml .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/python -m pip install --no-cache-dir --group prod

FROM python:3.14.10-slim-bookworm AS runtime

ENV PATH="/opt/venv/bin:${PATH}"

WORKDIR /app
COPY --from=dependencies /opt/venv /opt/venv
USER 10001:10001

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
