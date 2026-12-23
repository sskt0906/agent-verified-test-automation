"""画面（サーバー描画）SCR-01〜SCR-03。業務ルールは service に委ねる。"""
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from . import domain
from .errors import AppError

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

TIME_OPTIONS = [f"{m // 60:02d}:{m % 60:02d}" for m in range(9 * 60, 18 * 60 + 1, 30)]
STATUS_LABEL = {"reserved": "予約済み", "cancelled": "キャンセル済み"}


def _render(request, name, context, status=200):
    context = {"status_label": STATUS_LABEL, **context}
    return templates.TemplateResponse(request, name, context, status_code=status)


def _error_page(request, status, heading, message):
    return _render(
        request, "error.html",
        {"heading": heading, "message": message}, status=status,
    )


def build_web_router(service) -> APIRouter:
    router = APIRouter()

    @router.get("/", response_class=HTMLResponse)
    def reservation_list(request: Request):
        date_str = request.query_params.get("date") or service.now().date().isoformat()
        try:
            reservations = service.list_reservations(date_str)
        except AppError as e:
            if e.status == 422:
                return _render(request, "list.html", {
                    "date": date_str, "reservations": [],
                    "error_message": e.message, "field_errors": e.fields,
                }, status=422)
            return _error_page(request, 500, "取得に失敗しました", e.message)
        return _render(request, "list.html", {
            "date": date_str, "reservations": reservations,
            "error_message": None, "field_errors": {},
        })

    @router.get("/reservations/new", response_class=HTMLResponse)
    def reservation_new(request: Request):
        try:
            rooms = service.list_rooms()
        except AppError as e:
            return _error_page(request, 500, "取得に失敗しました", e.message)
        return _render(request, "new.html", {
            "rooms": rooms, "time_options": TIME_OPTIONS,
            "values": {"date": service.now().date().isoformat()},
            "error_message": None, "field_errors": {},
        })

    @router.post("/reservations", response_class=HTMLResponse)
    async def reservation_create(request: Request):
        form = await request.form()
        raw = {k: form.get(k) for k in
               ("room_id", "date", "start_time", "end_time", "booker_name", "purpose")}
        try:
            created = service.create_reservation(raw)
        except AppError as e:
            if e.status == 500:
                return _error_page(request, 500, "保存に失敗しました", e.message)
            try:
                rooms = service.list_rooms()
            except AppError:
                rooms = []
            # 検証失敗（重複含む）は422で再表示し、入力を保持する（05 第7章、TV-24）
            return _render(request, "new.html", {
                "rooms": rooms, "time_options": TIME_OPTIONS,
                "values": raw, "error_message": e.message, "field_errors": e.fields,
            }, status=422)
        return RedirectResponse(f"/reservations/{created['id']}", status_code=303)

    def _detail_context(reservation):
        res_date = domain.parse_date(reservation["date"])
        start_min = domain.parse_time_minutes(reservation["start_time"])
        cancellable = domain.can_cancel(
            reservation["status"], res_date, start_min, service.now()
        )
        return {"reservation": reservation, "cancellable": cancellable,
                "error_message": None}

    @router.get("/reservations/{reservation_id}", response_class=HTMLResponse)
    def reservation_detail(request: Request, reservation_id: str):
        if not reservation_id.lstrip("-").isdigit():
            return _error_page(request, 404, "予約が見つかりません",
                               "指定された予約が見つかりません")
        try:
            reservation = service.get_reservation(int(reservation_id))
        except AppError as e:
            if e.status == 404:
                return _error_page(request, 404, "予約が見つかりません", e.message)
            return _error_page(request, 500, "取得に失敗しました", e.message)
        return _render(request, "detail.html", _detail_context(reservation))

    @router.post("/reservations/{reservation_id}/cancel", response_class=HTMLResponse)
    def reservation_cancel(request: Request, reservation_id: str):
        if not reservation_id.lstrip("-").isdigit():
            return _error_page(request, 404, "予約が見つかりません",
                               "指定された予約が見つかりません")
        rid = int(reservation_id)
        try:
            service.cancel_reservation(rid)
        except AppError as e:
            if e.status == 404:
                return _error_page(request, 404, "予約が見つかりません", e.message)
            if e.status == 409:
                reservation = service.get_reservation(rid)
                context = _detail_context(reservation)
                context["error_message"] = e.message
                return _render(request, "detail.html", context, status=409)
            return _error_page(request, 500, "処理に失敗しました", e.message)
        return RedirectResponse(f"/reservations/{rid}", status_code=303)

    return router
