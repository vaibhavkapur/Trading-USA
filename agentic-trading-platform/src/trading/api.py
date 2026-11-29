import json
from html import escape
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse

from .desk import Desk
from .domain import ProposalRequest, ResearchRequest
from .tools import Refusal

STYLE = """
:root{color-scheme:light;font:16px/1.5 Inter,system-ui,sans-serif;color:#183328;background:#f6f7f2}
body{max-width:62rem;margin:4rem auto;padding:0 1.4rem}header{display:flex;align-items:baseline;justify-content:space-between;border-bottom:2px solid #285340}
h1{font:500 clamp(1.9rem,5vw,3rem)/1.15 Georgia,serif;margin:0 0 1rem}h2{font-weight:550}
a{color:#286149}form{display:flex;align-items:end;gap:.65rem;margin:1.5rem 0}label{display:grid;gap:.3rem}input,button{font:inherit;padding:.45rem .8rem;border:1px solid #96a89a;border-radius:4px}button{background:#24543d;color:white;cursor:pointer}
details{background:white;border-bottom:1px solid #d8e1d9;padding:.8rem 1rem}summary{cursor:pointer}time{font: .8rem monospace;color:#4b6459;margin-right:1em}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f7f4;padding:1rem}
"""


def create_app(path=Path(".state/desk.sqlite")):
    app = FastAPI(title="Paper research desk", version="1.0")
    desk = Desk(path)

    @app.exception_handler(Refusal)
    async def refusal(request: Request, exc: Refusal):
        return JSONResponse({"version": 1, "reason": str(exc)}, status_code=409)

    @app.post("/v1/research")
    def research(request: ResearchRequest):
        return desk.research(request)

    @app.post("/v1/proposals")
    def propose(request: ProposalRequest):
        return desk.propose(request)

    @app.get("/v1/history/{conversation}")
    def history(conversation: str):
        return {"version": 1, "events": desk.store.history(conversation)}

    @app.get("/", response_class=HTMLResponse)
    def viewer(
        conversation: str = Query(default="demo", pattern=r"^[a-zA-Z0-9_-]{1,64}$"),
    ):
        events = desk.store.history(conversation)
        cards = []
        for event in events:
            data = escape(json.dumps(event["payload"], indent=2, sort_keys=True))
            cards.append(
                f"<details><summary><time>{escape(event['at'])}</time>{escape(event['kind'])}</summary><pre>{data}</pre></details>"
            )
        rows = "".join(cards) or "<p>No events in this conversation.</p>"
        return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Paper desk · Audit trace</title><style>{STYLE}</style><main><header><h1>Paper desk</h1><a href="/docs">API reference</a></header>
        <h2>Conversation trace</h2><form><label>Conversation ID<input name="conversation" required maxlength="64" value="{escape(conversation, quote=True)}"></label><button>View trace</button></form>
        <p>{len(events)} events · <a href="/v1/history/{quote(conversation)}">View JSON</a></p>{rows}</main></html>"""

    return app
