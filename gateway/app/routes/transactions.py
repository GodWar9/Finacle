import asyncio
import random
from uuid import UUID

import grpc
import structlog
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

import ledger_pb2
from app.auth import get_current_merchant
from app.grpc_client import get_grpc_client
from app.models.schemas import (
    GetBalanceResponse,
    PostTransactionRequest,
    PostTransactionResponse,
    ReverseTransactionRequest,
)

logger = structlog.get_logger()
router = APIRouter(prefix="/api/v1", tags=["transactions"])


async def call_with_retry(operation, request):
    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            return await operation(request)
        except grpc.RpcError as exc:
            if exc.code() != grpc.StatusCode.ABORTED:
                raise
            if attempt == max_attempts - 1:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="ledger serialization retries exhausted",
                    headers={"Retry-After": "1"},
                ) from exc
            delay = random.uniform(0.5, 1.5) * 0.025 * (2 ** attempt)
            logger.warning("grpc_aborted_retry", attempt=attempt + 1, delay=delay)
            await asyncio.sleep(delay)


@router.post("/transactions", response_model=PostTransactionResponse, status_code=status.HTTP_201_CREATED)
async def post_transaction(
    req: PostTransactionRequest,
    request: Request,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    merchant_id: str = Depends(get_current_merchant),
):
    client = await get_grpc_client()

    entries = [
        ledger_pb2.LedgerEntry(
            account_id=str(e.account_id),
            direction=e.direction,
            amount_minor=e.amount_minor,
            currency=e.currency,
        )
        for e in req.entries
    ]

    grpc_req = ledger_pb2.PostTransactionRequest(
        merchant_id=merchant_id,
        idempotency_key=idempotency_key,
        transaction_type=req.transaction_type,
        reference_id=req.reference_id or "",
        entries=entries,
        narrative=req.narrative or "",
    )

    try:
        resp = await call_with_retry(client.post_transaction, grpc_req)
        return PostTransactionResponse(
            transaction_id=UUID(resp.transaction_id),
            status=resp.status,
            posted_at_unix_ms=resp.posted_at_unix_ms,
        )
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.ALREADY_EXISTS:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=e.details())
        if e.code() == grpc.StatusCode.NOT_FOUND:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=e.details())
        if e.code() == grpc.StatusCode.INVALID_ARGUMENT:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.details())
        logger.error("grpc_error", error=str(e), code=e.code(), merchant_id=merchant_id)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"ledger core error: {e.details()}")


@router.get("/accounts/{account_id}/balance", response_model=GetBalanceResponse)
async def get_balance(account_id: UUID, merchant_id: str = Depends(get_current_merchant)):
    client = await get_grpc_client()

    grpc_req = ledger_pb2.GetBalanceRequest(account_id=str(account_id), merchant_id=merchant_id)

    try:
        resp = await client.get_balance(grpc_req)
        return GetBalanceResponse(
            account_id=UUID(resp.account_id),
            balance_minor=resp.balance_minor,
            currency=resp.currency,
            as_of_unix_ms=resp.as_of_unix_ms,
        )
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.NOT_FOUND:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=e.details())
        logger.error("grpc_error", error=str(e), code=e.code(), merchant_id=merchant_id)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"ledger core error: {e.details()}")


@router.post("/transactions/{transaction_id}/reverse", response_model=PostTransactionResponse)
async def reverse_transaction(
    transaction_id: UUID,
    req: ReverseTransactionRequest,
    merchant_id: str = Depends(get_current_merchant),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
):
    client = await get_grpc_client()

    if req.idempotency_key != idempotency_key:
        raise HTTPException(400, "Body and header idempotency keys must match")

    grpc_req = ledger_pb2.ReverseTransactionRequest(
        merchant_id=merchant_id,
        transaction_id=str(transaction_id),
        idempotency_key=req.idempotency_key,
        reason=req.reason,
    )

    try:
        resp = await call_with_retry(client.reverse_transaction, grpc_req)
        return PostTransactionResponse(
            transaction_id=UUID(resp.transaction_id),
            status=resp.status,
            posted_at_unix_ms=resp.posted_at_unix_ms,
        )
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.ALREADY_EXISTS:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=e.details())
        elif e.code() == grpc.StatusCode.NOT_FOUND:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=e.details())
        logger.error("grpc_error", error=str(e), code=e.code(), merchant_id=merchant_id)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"ledger core error: {e.details()}")
