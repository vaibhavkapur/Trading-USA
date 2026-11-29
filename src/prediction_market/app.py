from importlib.resources import files

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from plotly.offline import get_plotlyjs

from .observations import MarketView
from .report import Report


def dashboard(report: Report) -> str:
    assets = files("prediction_market").joinpath("assets")
    # JSON is embedded in a script data block. Escape HTML parsing delimiters
    # before inserting content so that fixture text cannot terminate the block.
    data = (
        report.model_dump_json()
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )
    return (
        assets.joinpath("dashboard.html")
        .read_text()
        .replace("/* APP_CSS */", assets.joinpath("dashboard.css").read_text())
        .replace("/* APP_JS */", assets.joinpath("dashboard.js").read_text())
        .replace("/* PLOTLY */", get_plotlyjs())
        .replace("<!-- REPORT_JSON -->", data)
    )


def create_app(report: Report) -> FastAPI:
    app = FastAPI(
        title="Prediction Market Analytics", version="1", docs_url=None, redoc_url=None
    )
    html = dashboard(report)
    by_ticker = {m.contract.ticker: m for m in report.markets}

    @app.get("/", response_class=HTMLResponse)
    def index():
        return html

    @app.get("/api/v1/report")
    def analytics() -> Report:
        return report

    @app.get("/api/v1/markets/{ticker}")
    def market(ticker: str) -> MarketView:
        if ticker not in by_ticker:
            raise HTTPException(404, "unknown contract")
        return by_ticker[ticker]

    return app
