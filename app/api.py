"""JSON API（API-01〜API-05）。入力受け取りと応答整形のみ。"""
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .errors import err
from .schemas import CREATE_FIELDS


def _parse_id(raw: str) -> int:
    if not raw.lstrip("-").isdigit():
        raise err("ERR-03", "予約IDは整数で指定してください", 422,
                  {"id": "予約IDは整数で指定してください"})
    return int(raw)


def build_api_router(service) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/rooms")
    def list_rooms():
        return service.list_rooms()

    @router.get("/reservations")
    def list_reservations(request: Request):
        return service.list_reservations(request.query_params.get("date"))

    @router.post("/reservations", status_code=201)
    async def create_reservation(request: Request):
        try:
            body = json.loads(await request.body() or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise err("ERR-03", "リクエスト本文はJSON形式で送信してください", 422)
        if not isinstance(body, dict):
            raise err("ERR-03", "リクエスト本文はJSONオブジェクトで送信してください", 422)
        raw = {k: body.get(k) for k in CREATE_FIELDS}
        return service.create_reservation(raw)

    @router.get("/reservations/{reservation_id}")
    def get_reservation(reservation_id: str):
        return service.get_reservation(_parse_id(reservation_id))

    @router.post("/reservations/{reservation_id}/cancel")
    def cancel_reservation(reservation_id: str):
        return service.cancel_reservation(_parse_id(reservation_id))

    return router
