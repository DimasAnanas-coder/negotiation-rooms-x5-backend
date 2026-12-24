FROM python:3.14.10-slim-bookworm

WORKDIR /app
RUN python -m pip install --no-cache-dir fastapi uvicorn
COPY . .

USER 10001:10001
EXPOSE 9000
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9000"]
