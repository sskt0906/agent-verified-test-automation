"""業務ルール（純粋関数）。DB・通信・現在時刻の直接取得を持ち込まない。

根拠: 02-requirements.md 第5〜8章、05-api-spec.md 第4章（検証順序）。
検証順序: 形式と必須(ERR-01, ERR-03) → 文字数(ERR-02) → 時刻範囲と単位(ERR-03, ERR-04)
→ 前後関係と長さ(ERR-05, ERR-06) → 過去判定(ERR-07) → 重複(ERR-08、service/repository側)。
複数のエラーがある場合は項目ごとにまとめて返す。主コードは検証順序で最も早いもの。
"""
import re
from datetime import date, datetime, time

OPEN_MIN = 9 * 60
CLOSE_MIN = 18 * 60
MIN_DURATION = 30
MAX_DURATION = 120
NAME_MAX = 50
PURPOSE_MAX = 100

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^(\d{2}):(\d{2})$")

# 検証順序の段階。主コード決定に使う。
_STAGE = {
    "ERR-01": 1, "ERR-03": 1, "ERR-02": 2, "ERR-04": 3,
    "ERR-05": 4, "ERR-06": 4, "ERR-07": 5, "ERR-08": 6,
}

_MESSAGES = {
    "ERR-01": "必須項目が未入力です",
    "ERR-02": "文字数の上限を超えています",
    "ERR-03": "日付・時刻の形式が不正です",
    "ERR-04": "予約可能時間は09:00から18:00までです",
    "ERR-05": "終了時刻は開始時刻より後にしてください",
    "ERR-06": "予約時間は30分以上2時間以下にしてください",
    "ERR-07": "過去の日時には予約できません",
    "ERR-08": "同じ会議室で時間が重なる予約があります",
}


class FieldError:
    def __init__(self, code: str, field: str, reason: str):
        self.code = code
        self.field = field
        self.reason = reason

    @property
    def stage(self) -> int:
        return _STAGE[self.code]


def parse_date(value) -> date | None:
    if not isinstance(value, str) or not _DATE_RE.match(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def parse_time_minutes(value) -> int | None:
    if not isinstance(value, str):
        return None
    m = _TIME_RE.match(value)
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2))
    if hour > 23 or minute > 59:
        return None
    return hour * 60 + minute


def overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    """接する時刻（a_end == b_start 等）は重複としない（BR-06）。"""
    return a_start < b_end and b_start < a_end


def can_cancel(status: str, res_date: date, start_min: int, now: datetime) -> bool:
    """予約済みかつ開始前のみキャンセル可（BR-08）。"""
    if status != "reserved":
        return False
    start_dt = datetime.combine(res_date, time(start_min // 60, start_min % 60))
    return start_dt > now


def validate_create(raw: dict, now: datetime) -> tuple[dict | None, list[FieldError]]:
    """入力を検証し、(正規化済み値, エラー一覧) を返す。エラーがあれば値は None。

    会議室の存在確認は repository が必要なため service 側で行う。
    """
    errors: list[FieldError] = []
    normalized: dict = {}

    # --- 段階1: 必須と形式 (ERR-01, ERR-03) ---
    room_id = raw.get("room_id")
    if room_id is None or room_id == "":
        errors.append(FieldError("ERR-01", "room_id", "会議室を選択してください"))
    elif isinstance(room_id, bool) or not isinstance(room_id, int):
        # 画面フォームからは文字列で来るため、数字文字列は許容する
        if isinstance(room_id, str) and room_id.strip().lstrip("-").isdigit():
            normalized["room_id"] = int(room_id)
        else:
            errors.append(FieldError("ERR-01", "room_id", "会議室の指定が不正です"))
    else:
        normalized["room_id"] = room_id

    raw_date = raw.get("date")
    parsed_date = None
    if raw_date is None or (isinstance(raw_date, str) and raw_date.strip() == ""):
        errors.append(FieldError("ERR-01", "date", "予約日を入力してください"))
    else:
        parsed_date = parse_date(raw_date.strip() if isinstance(raw_date, str) else raw_date)
        if parsed_date is None:
            errors.append(FieldError("ERR-03", "date", "予約日はYYYY-MM-DD形式で入力してください"))
        else:
            normalized["date"] = parsed_date.isoformat()

    minutes: dict[str, int | None] = {}
    for field, label in (("start_time", "開始時刻"), ("end_time", "終了時刻")):
        value = raw.get(field)
        if value is None or (isinstance(value, str) and value.strip() == ""):
            errors.append(FieldError("ERR-01", field, f"{label}を入力してください"))
            minutes[field] = None
        else:
            parsed = parse_time_minutes(value.strip() if isinstance(value, str) else value)
            if parsed is None:
                errors.append(FieldError("ERR-03", field, f"{label}はHH:MM形式で入力してください"))
            minutes[field] = parsed
            if parsed is not None:
                normalized[field] = f"{parsed // 60:02d}:{parsed % 60:02d}"

    name_raw = raw.get("booker_name")
    name = name_raw.strip() if isinstance(name_raw, str) else ""
    if name == "":
        errors.append(FieldError("ERR-01", "booker_name", "予約者名を入力してください"))
    else:
        normalized["booker_name"] = name

    purpose_raw = raw.get("purpose")
    purpose = purpose_raw.strip() if isinstance(purpose_raw, str) else ""
    normalized["purpose"] = purpose if purpose else None

    # --- 段階2: 文字数 (ERR-02) ---
    if name and len(name) > NAME_MAX:
        errors.append(FieldError("ERR-02", "booker_name", f"予約者名は{NAME_MAX}文字以下にしてください"))
    if purpose and len(purpose) > PURPOSE_MAX:
        errors.append(FieldError("ERR-02", "purpose", f"目的は{PURPOSE_MAX}文字以下にしてください"))

    # --- 段階3: 時刻範囲と単位 (ERR-03, ERR-04) ---
    start_min, end_min = minutes["start_time"], minutes["end_time"]
    for field, label, value in (
        ("start_time", "開始時刻", start_min),
        ("end_time", "終了時刻", end_min),
    ):
        if value is None:
            continue
        if value % 30 != 0:
            errors.append(FieldError("ERR-03", field, f"{label}は30分単位で入力してください"))
        if value < OPEN_MIN or value > CLOSE_MIN:
            errors.append(FieldError("ERR-04", field, f"{label}は09:00から18:00の範囲で入力してください"))

    # --- 段階4: 前後関係と長さ (ERR-05, ERR-06) ---
    if start_min is not None and end_min is not None:
        if end_min <= start_min:
            errors.append(FieldError("ERR-05", "end_time", "終了時刻は開始時刻より後にしてください"))
        elif not (MIN_DURATION <= end_min - start_min <= MAX_DURATION):
            errors.append(FieldError("ERR-06", "end_time", "予約時間は30分以上2時間以下にしてください"))

    # --- 段階5: 過去判定 (ERR-07) ---
    if parsed_date is not None and start_min is not None:
        start_dt = datetime.combine(parsed_date, time(start_min // 60, start_min % 60))
        if start_dt <= now:
            errors.append(FieldError("ERR-07", "start_time", "過去の日時には予約できません"))

    if errors:
        return None, errors
    return normalized, []


def primary_code(errors: list[FieldError]) -> str:
    return min(errors, key=lambda e: e.stage).code


def message_for(code: str) -> str:
    return _MESSAGES[code]


def fields_dict(errors: list[FieldError]) -> dict:
    fields: dict[str, str] = {}
    for e in errors:
        fields.setdefault(e.field, e.reason)
    return fields
