import logging

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.logger import configure_logging, logger
from app.main import app


@pytest.mark.parametrize("debug", [True, False])
def test_healthcheck_debug_logging(debug, monkeypatch, caplog):
    monkeypatch.setattr(settings, "debug", debug)
    previous_level = logger.level
    try:
        configure_logging()

        # Capture DEBUG records without overriding the application logger level.
        with caplog.at_level(logging.DEBUG):
            with TestClient(app) as client:
                response = client.get("/api/v1/health")
    finally:
        logger.setLevel(previous_level)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    messages = [
        record.message
        for record in caplog.records
        if record.name == logger.name and record.levelno == logging.DEBUG
    ]
    assert messages == (["Health check requested"] if debug else [])
