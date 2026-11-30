"""Loopback control plane. CLI-provisioned roles and a fixed account per offline session."""

from collections import defaultdict, deque
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
import hmac
import json
import os
import secrets
from threading import Lock
from time import monotonic
from typing import Optional
import asyncio

from fastapi import Body, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from jsonschema import Draft202012Validator
from .adapters import REGISTRY, RISK
from .common import HOME, MONOREPO, STATE, DeskError, require
from .contracts import REQUESTS
from .research import finish
from .service import Desk
from .store import get

ROLES = ("researcher", "proposer", "approver", "operator")


def credentials(root):
    root.mkdir(parents=True, exist_ok=True)
    path = root / "roles.json"
    if not path.exists():
        temp = root / ("." + secrets.token_hex(12))
        with os.fdopen(
            os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as f:
            json.dump({r: secrets.token_urlsafe(32) for r in ROLES}, f)
        try:
            os.link(temp, path)
        except FileExistsError:
            pass
        finally:
            temp.unlink()
    return json.loads(path.read_text())


def create_app(root=STATE):
    require(os.getenv("TRADING_MODE", "simulation") == "simulation", "MODE_MISMATCH")
    desk = Desk(root / "session")
    desk.replay()
    tokens = credentials(root)
    pending = set()
    mutex = Lock()
    pool = ThreadPoolExecutor(max_workers=1)
    windows = defaultdict(deque)

    def launch(ticket):
        with mutex:
            if ticket in pending:
                return
            pending.add(ticket)

        def work():
            try:
                finish(desk, ticket)
            finally:
                with mutex:
                    pending.discard(ticket)

        pool.submit(work)

    @asynccontextmanager
    async def lifespan(app):
        for t in desk.snapshot()["ticket"]:
            if t["status"] == "queued":
                launch(t["id"])
        yield
        pool.shutdown(wait=True)

    app = FastAPI(
        title="Northline • US simulation desk", version="1.0", lifespan=lifespan
    )
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"]
    )
    base = "/api/v1"

    @app.exception_handler(DeskError)
    async def failure(request, exc):
        status = {
            "FORBIDDEN": 403,
            "NOT_FOUND": 404,
            "UNAUTHENTICATED": 401,
            "RATE_LIMITED": 429,
            "INVALID_REQUEST": 422,
        }.get(exc.code, 409)
        return JSONResponse(
            {
                "error": exc.code,
                "message": str(exc),
                "correlation_id": request.state.request_id,
            },
            status_code=status,
        )

    @app.middleware("http")
    async def boundary(request, call_next):
        request.state.request_id = secrets.token_hex(8)
        if request.method == "POST":
            # Reject oversized/chunked bodies before parsing and disallow cross-origin mutations.
            size = request.headers.get("content-length", "")
            if not size.isdigit() or int(size) > 16384:
                return JSONResponse({"error": "BODY_LIMIT"}, status_code=413)
            origin = request.headers.get("origin")
            if origin and origin != str(request.base_url).rstrip("/"):
                return JSONResponse({"error": "ORIGIN_DENIED"}, status_code=403)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def mutate(request, action, data):
        auth = request.headers.get("authorization", "")
        role = next(
            (
                r
                for r in ROLES
                if hmac.compare_digest(auth.encode(), ("Bearer " + tokens[r]).encode())
            ),
            None,
        )
        require(role is not None, "UNAUTHENTICATED")
        with mutex:
            now = monotonic()
            queue = windows[role]
            while queue and now - queue[0] > 60:
                queue.popleft()
            require(len(queue) < 120, "RATE_LIMITED")
            queue.append(now)
        if data.get("mode", "simulation") != "simulation":
            raise DeskError("MODE_MISMATCH")
        if not Draft202012Validator(REQUESTS[action]).is_valid(data):
            raise DeskError("INVALID_REQUEST")
        result = desk.command(
            role, action, data, request.headers.get("idempotency-key")
        )
        if action == "research" and result["status"] == "queued":
            launch(result["id"])
        return result

    def read_desk(view):
        require(view in {"session", "demo"}, "INVALID_VIEW")
        if view == "demo":
            require((root / "demo" / "desk.sqlite").exists(), "NOT_FOUND")
            return Desk(root / "demo")
        return desk

    @app.get(base + "/health/ready")
    def health():
        required = [
            MONOREPO / RISK / "target/release/risk-snapshot",
            MONOREPO / "execution-management-system/build/ems_plan",
            MONOREPO / "smart-order-routing-engine/target/release/sor",
            MONOREPO / "statistical-arbitrage-platform/.venv/bin/statarb",
        ]
        missing = [p.name for p in required if not p.is_file()]
        return JSONResponse(
            dict(ready=not missing, mode="simulation", missing=missing),
            status_code=503 if missing else 200,
        )

    @app.get(base + "/state")
    def state(view: str = "session"):
        d = read_desk(view)
        snap = d.snapshot()
        from .portfolio import valuation

        snap["valuation"] = valuation(snap)
        snap["reconciliation"] = d.reconcile()
        snap["tca"] = [d.tca(o["id"]) for o in snap["order"]]
        snap["demo_available"] = (root / "demo" / "desk.sqlite").exists()
        return snap

    @app.get(base + "/integrations")
    def components():
        return [
            dict(
                r,
                **{
                    "check": json.loads((root / "checks" / (k + ".json")).read_text())
                    if (root / "checks" / (k + ".json")).exists()
                    else None
                },
            )
            for k, r in REGISTRY.items()
        ]

    @app.get(base + "/integrations/{name}")
    def component(name: str):
        path = root / "components" / (name + ".json")
        require(name in REGISTRY and path.is_file(), "NOT_FOUND")
        return FileResponse(path, media_type="application/json")

    @app.get(base + "/instruments")
    def instruments():
        return [
            dict(
                symbol=s,
                asset_class="US equity",
                currency="USD",
                tick_cents=1,
                lot=1,
                venue="simulated",
            )
            for s in ("ALFA", "BRAV")
        ]

    @app.get(base + "/market/snapshot")
    def quotes():
        return desk.snapshot()["quote"]

    @app.get(base + "/audit")
    def audit(view: str = "session", correlation: Optional[str] = None):
        return read_desk(view).audit(correlation)

    @app.get(base + "/events/stream")
    async def stream(request: Request, after: int = 0):
        async def generate():
            header = request.headers.get("last-event-id", "")
            cursor = max(after, int(header) if header.isdigit() else 0)
            while not await request.is_disconnected():
                with desk.tx(False) as db:
                    rows = db.execute(
                        "SELECT seq,body FROM journal WHERE seq>? ORDER BY seq LIMIT 100",
                        (cursor,),
                    ).fetchall()
                for seq, body in rows:
                    cursor = seq
                    yield f"id: {seq}\ndata: {body}\n\n"
                if not rows:
                    yield ": heartbeat\n\n"
                await asyncio.sleep(1)

        return StreamingResponse(generate(), media_type="text/event-stream")

    def obj(kind, key):
        with desk.tx(False) as db:
            return get(db, kind, key)

    @app.get(base + "/portfolios/{key}")
    def portfolio(key: str):
        return obj("account", key)

    @app.get(base + "/backtests/{key}")
    def backtest(key: str):
        try:
            return obj("run", key)
        except DeskError:
            t = obj("ticket", key)
            return dict(t, run=obj("run", t["run_id"]) if t.get("run_id") else None)

    @app.get(base + "/orders/{key}")
    def order(key: str):
        return obj("order", key)

    @app.get(base + "/risk/decisions/{key}")
    def decision(key: str):
        return obj("order", key)["decision"]

    @app.get(base + "/tca/{key}")
    def tca(key: str):
        return desk.tca(key)

    def bind(path, action, identity=None):
        if identity:

            def endpoint(key: str, request: Request, data: dict = Body(...)):
                require(identity not in data, "INVALID_REQUEST")
                return mutate(request, action, {**data, identity: key})
        else:

            def endpoint(request: Request, data: dict = Body(...)):
                return mutate(request, action, data)

        app.add_api_route(base + path, endpoint, methods=["POST"], name=action + path)

    for path, action in {
        "/research/tickets": "research",
        "/backtests": "research",
        "/proposals": "propose",
        "/orders": "submit",
        "/risk/kill-switch": "switch",
        "/risk/policy": "policy",
        "/market/checkpoint": "market",
        "/clock/advance": "advance",
    }.items():
        bind(path, action)
    bind("/proposals/{key}/approve", "approve", "proposal_id")
    for action in (
        "cancel",
        "confirm_cancel",
        "prepare",
        "deliver",
        "recover",
        "correct",
    ):
        bind("/orders/{key}/" + action, action, "order_id")
    app.mount("/", StaticFiles(directory=HOME / "frontend", html=True), name="terminal")
    return app
