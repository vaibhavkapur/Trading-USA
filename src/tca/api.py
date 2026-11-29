from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from .report import TABLES


def app_for(directory: Path) -> FastAPI:
    app = FastAPI(title="Execution quality report", version="1.0.0", docs_url=None, redoc_url=None)
    files = {"index.html", "report.json", "checksums.json"} | {
        f"{name}.{ext}" for name in TABLES for ext in ("parquet", "csv")
    }

    @app.get("/")
    def dashboard():
        return FileResponse(directory / "index.html", media_type="text/html")

    @app.get("/{name}")
    def artifact(name: str):
        if name not in files or not (directory / name).is_file():
            raise HTTPException(status_code=404, detail="Unknown report file")
        return FileResponse(directory / name)

    return app
