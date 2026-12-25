import pytest
from load_test.load_test import post_transaction


class Response:
    status = 201

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def text(self):
        return ""


class Session:
    def __init__(self):
        self.requests = []

    def post(self, url, **kwargs):
        self.requests.append(kwargs)
        return Response()


@pytest.mark.asyncio
async def test_replay_sends_same_body_and_raw_api_key(monkeypatch):
    monkeypatch.setenv("LOAD_TEST_API_KEY", "test-secret")
    session = Session()
    for _ in range(2):
        await post_transaction(session, "http://test", ["a", "b"], "same-key")
    assert session.requests[0]["json"] == session.requests[1]["json"]
    assert session.requests[0]["headers"]["X-API-Key"] == "test-secret"


@pytest.mark.asyncio
async def test_missing_key_fails_before_sending(monkeypatch):
    monkeypatch.delenv("LOAD_TEST_API_KEY", raising=False)
    session = Session()
    with pytest.raises(ValueError, match="API key"):
        await post_transaction(session, "http://test", ["a", "b"], "same-key")
    assert not session.requests
