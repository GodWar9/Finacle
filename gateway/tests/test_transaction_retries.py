from unittest.mock import AsyncMock

import grpc
import pytest

from app.routes.transactions import call_with_retry


class RpcFailure(grpc.RpcError):
    def __init__(self, code):
        self._code = code

    def code(self):
        return self._code

    def details(self):
        return "test failure"


@pytest.mark.asyncio
async def test_retry_aborted_then_succeed(monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr("app.routes.transactions.asyncio.sleep", sleep)
    operation = AsyncMock(side_effect=[RpcFailure(grpc.StatusCode.ABORTED), "ok"])
    request = object()
    assert await call_with_retry(operation, request) == "ok"
    assert operation.await_count == 2
    assert all(call.args == (request,) for call in operation.await_args_list)
    assert sleep.await_args.args[0] > 0


@pytest.mark.asyncio
async def test_exhausted_aborted_is_retryable(monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setattr("app.routes.transactions.asyncio.sleep", AsyncMock())
    operation = AsyncMock(side_effect=RpcFailure(grpc.StatusCode.ABORTED))
    with pytest.raises(HTTPException) as exc:
        await call_with_retry(operation, object())
    assert exc.value.status_code == 503
    assert operation.await_count == 3
