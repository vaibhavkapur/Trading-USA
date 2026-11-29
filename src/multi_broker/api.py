import asyncio
import json
from typing import Annotated

from fastapi import FastAPI, Header, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import CAPABILITIES
from .domain import EngineError, OrderIntent
from .engine import Engine


def create_app(engine: Engine) -> FastAPI:
    app = FastAPI(title="Multi-Broker Trading Engine", version="1")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        origin = request.headers.get("origin")
        if (
            request.method not in ("GET", "HEAD", "OPTIONS")
            and origin
            and origin != str(request.base_url).rstrip("/")
        ):
            return JSONResponse(
                {"code": "foreign_origin", "detail": "Expected a same-origin request"},
                status_code=403,
            )
        return await call_next(request)

    @app.exception_handler(EngineError)
    async def engine_error(_request, error):
        return JSONResponse(
            {"schema_version": 1, "code": error.code, "detail": str(error)},
            status_code=error.http_status,
        )

    @app.get("/v1/brokers")
    def brokers():
        return {
            "schema_version": 1,
            "mode": "alpaca-paper" if engine.paper else "fixtures",
            "capabilities": {b: CAPABILITIES[b] for b in engine.adapters},
        }

    @app.post("/v1/orders")
    def submit(intent: OrderIntent):
        return engine.submit(intent)

    @app.get("/v1/orders/{order_id}")
    def status(order_id: str):
        return engine.get(order_id)

    @app.post("/v1/orders/{order_id}/cancel")
    def cancel(order_id: str):
        return engine.cancel(order_id)

    @app.post("/v1/orders/{order_id}/reconcile")
    def reconcile(order_id: str):
        return engine.reconcile(order_id)

    @app.get("/v1/accounts/{broker}")
    def account(broker: str):
        return engine.account(broker)

    @app.post("/v1/outbox/drain")
    def drain():
        return engine.drain()

    @app.get("/v1/events")
    def events(
        after: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    ):
        return engine.events(after, limit)

    @app.get("/v1/events/stream")
    async def stream(
        request: Request,
        after: Annotated[int, Query(ge=0)] = 0,
        follow: bool = True,
        last_event_id: Annotated[int | None, Header(ge=0)] = None,
    ):
        async def generate():
            cursor = max(after, last_event_id or 0)
            while not await request.is_disconnected():
                batch = await asyncio.to_thread(engine.events, cursor)
                for event in batch:
                    cursor = event["seq"]
                    yield f"id: {cursor}\nevent: {event['kind']}\ndata: {json.dumps(event)}\n\n"
                if len(batch) == 100:
                    continue
                if not follow:
                    break
                if not batch:
                    yield ": heartbeat\n\n"
                await asyncio.sleep(1)

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )

    return app
