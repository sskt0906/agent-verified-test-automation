"""ユースケース。domain と repository を組み合わせる。

画面（web.py）とAPI（api.py）は同じ service を呼び、判定を二重実装しない
（05-api-spec.md 第7章）。DB起因の例外は ERR-11 へ変換する。
"""
import sqlite3
from datetime import datetime

from . import domain
from .errors import AppError, err
from .repository import OverlapError, Repository


def reservation_dict(row: dict) -> dict:
    return {
        "id": row["id"],
        "room_id": row["room_id"],
        "room_name": row["room_name"],
        "date": row["date"],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "booker_name": row["booker_name"],
        "purpose": row["purpose"],
        "status": row["status"],
    }


class ReservationService:
    def __init__(self, repository: Repository, clock):
        self.repo = repository
        self.clock = clock

    def now(self) -> datetime:
        return self.clock()

    def _guard(self, fn):
        try:
            return fn()
        except AppError:
            raise
        except sqlite3.Error:
            raise err("ERR-11", "データの取得に失敗しました。時間をおいて再度お試しください", 500)

    def list_rooms(self) -> list[dict]:
        return self._guard(self.repo.list_rooms)

    def list_reservations(self, date_str) -> list[dict]:
        parsed = domain.parse_date(date_str) if isinstance(date_str, str) else None
        if parsed is None:
            raise err(
                "ERR-03", "日付はYYYY-MM-DD形式で指定してください", 422,
                {"date": "日付はYYYY-MM-DD形式で入力してください"},
            )
        rows = self._guard(lambda: self.repo.list_reservations(parsed.isoformat()))
        return [reservation_dict(r) for r in rows]

    def create_reservation(self, raw: dict) -> dict:
        now = self.now()
        values, errors = domain.validate_create(raw, now)
        # 会議室の存在確認（ERR-01）。room_id が整数として読めた場合のみ行う。
        room_id = raw.get("room_id")
        room_id_int = None
        if isinstance(room_id, int) and not isinstance(room_id, bool):
            room_id_int = room_id
        elif isinstance(room_id, str) and room_id.strip().lstrip("-").isdigit():
            room_id_int = int(room_id)
        if room_id_int is not None:
            exists = self._guard(lambda: self.repo.room_exists(room_id_int))
            if not exists:
                errors.append(domain.FieldError("ERR-01", "room_id", "指定された会議室が存在しません"))
        if errors:
            code = domain.primary_code(errors)
            raise err(code, domain.message_for(code), 422, domain.fields_dict(errors))
        try:
            row = self.repo.create_reservation(values, now.isoformat(timespec="seconds"))
        except OverlapError:
            raise err(
                "ERR-08", domain.message_for("ERR-08"), 409,
                {"start_time": "重なる予約があります"},
            )
        except sqlite3.Error:
            raise err("ERR-11", "データの保存に失敗しました。時間をおいて再度お試しください", 500)
        return reservation_dict(row)

    def get_reservation(self, reservation_id: int) -> dict:
        row = self._guard(lambda: self.repo.get_reservation(reservation_id))
        if row is None:
            raise err("ERR-09", "指定された予約が見つかりません", 404)
        return reservation_dict(row)

    def cancel_reservation(self, reservation_id: int) -> dict:
        now = self.now()
        current = self.get_reservation(reservation_id)  # 存在しなければ ERR-09
        res_date = domain.parse_date(current["date"])
        start_min = domain.parse_time_minutes(current["start_time"])
        if not domain.can_cancel(current["status"], res_date, start_min, now):
            if current["status"] == "cancelled":
                reason = "この予約は既にキャンセル済みです"
            else:
                reason = "開始時刻を過ぎた予約はキャンセルできません"
            raise err("ERR-10", reason, 409)
        updated = self._guard(
            lambda: self.repo.cancel_reservation(
                reservation_id, now.isoformat(timespec="seconds")
            )
        )
        if not updated:
            # 同時操作で先にキャンセルされていた場合
            raise err("ERR-10", "この予約は既にキャンセル済みです", 409)
        return self.get_reservation(reservation_id)
