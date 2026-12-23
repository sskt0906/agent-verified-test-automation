"""アプリ生成とルーター登録のみ。

環境変数:
- RESERVATION_DB_PATH: SQLiteファイルの場所（既定 data/reservations.db）
- RESERVATION_FIXED_NOW: テスト用の固定時刻（例 2026-12-23T08:00:00）。
  テスト用途のみ。本番運用は対象外（01-project-charter.md 第7章）。
"""
import logging
import os
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import build_api_router
from .clock import make_clock
from .errors import AppError, err
from .repository import Repository
from .service import ReservationService
from .web import build_web_router

logger = logging.getLogger(__name__)


def create_app(db_path: str | None = None, fixed_now: datetime | None = None) -> FastAPI:
    if db_path is None:
        db_path = os.environ.get("RESERVATION_DB_PATH", "data/reservations.db")
    parent = Path(db_path).parent
    if str(parent) not in ("", "."):
        try:
            parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass  # DBが使えない状態は ERR-11 として応答する（TV-23）
    service = ReservationService(Repository(db_path), make_clock(fixed_now))

    # 設計にない入口を作らないため、標準のドキュメント画面は無効化する
    app = FastAPI(title="会議室予約管理（テスト自動化ポートフォリオ・仮称）",
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.service = service

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse(status_code=exc.status, content=exc.to_dict())

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception):
        logger.exception("unhandled error")
        e = err("ERR-11", "データの取得に失敗しました。時間をおいて再度お試しください", 500)
        return JSONResponse(status_code=500, content=e.to_dict())

    app.include_router(build_api_router(service))
    app.include_router(build_web_router(service))
    app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")),
              name="static")
    return app


app = create_app()
