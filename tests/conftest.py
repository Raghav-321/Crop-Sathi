"""Run the real FastAPI app in process, including requests from Streamlit's test thread."""
from functools import partial

import httpx
import pytest
from anyio.from_thread import start_blocking_portal

from backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCOUNT_DB", str(tmp_path / "accounts.sqlite"))
    # One event loop per test keeps the 951-request sweep inexpensive.
    with start_blocking_portal() as portal:
        session = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")
        with portal.wrap_async_context_manager(session):
            class LocalClient:
                def request(self, method, path, **kwargs):
                    return portal.call(partial(session.request, method, path, **kwargs))

                def get(self, path, **kwargs):
                    return self.request("GET", path, **kwargs)

                def post(self, path, **kwargs):
                    return self.request("POST", path, **kwargs)

            client = LocalClient()
            credentials = dict(identifier="fixture@example.org", password="test-password")
            client.post("/auth/register", json=credentials)
            token = client.post("/auth/login", json=credentials).json()["token"]
            session.headers["Authorization"] = "Bearer " + token
            yield client
