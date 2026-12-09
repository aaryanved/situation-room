"""HTTP API for the situation view."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from situation_room import __version__
from situation_room.paths import default_db_path, frontend_dist
from situation_room.queries import bootstrap, coverage, situation


def _db() -> Path:
    return Path(os.environ.get("SITUATION_ROOM_DB") or default_db_path())


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def create_app() -> FastAPI:
    app = FastAPI(title="Situation Room", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict:
        db = _db()
        return {"ok": db.exists(), "db": str(db), "version": __version__}

    @app.get("/api/bootstrap")
    def bootstrap_route() -> dict:
        return _call(bootstrap, _db())

    @app.get("/api/coverage")
    def coverage_route(team_id: str, map: str, side: str) -> dict:
        return _call(coverage, _db(), team_id, map, side)

    @app.get("/api/situation")
    def situation_route(
        team_id: str = Query(...),
        map: str = Query(...),
        side: str = Query(...),
        economy: str = Query("any"),
        numbers: str = Query("any"),
        pressure: str = Query("any"),
        pattern: str = Query("any"),
    ) -> dict:
        return _call(
            situation,
            _db(),
            {
                "team_id": team_id,
                "map": map,
                "side": side,
                "economy": economy,
                "numbers": numbers,
                "pressure": pressure,
                "pattern": pattern,
            },
        )

    dist = frontend_dist()
    if dist.exists():
        assets = dist / "assets"
        if assets.exists():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(dist / "index.html")

        @app.get("/{path:path}")
        def spa(path: str) -> FileResponse:
            candidate = (dist / path).resolve()
            if candidate.is_file() and dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")

    return app


app = create_app()
